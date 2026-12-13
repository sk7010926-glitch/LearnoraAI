"""Windows M2 integration tests. Never open the application's database."""
import os
import sqlite3
import subprocess
import sys
import unittest
import uuid
from contextlib import closing
from unittest.mock import patch

from backend.app.storage import guard, repository as repo
from backend.app.storage.repository import RepositoryError, Unit
from backend.tests.test_guard import powershell


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.name = "m2-" + uuid.uuid4().hex + ".sqlite3"
        self.enterContext(patch.object(repo, "_NAME", self.name))
        self.root = self.enterContext(guard.checked_root())
        self.path = self.root / self.name
        self.paths = [self.path.with_name(self.name + suffix)
                      for suffix in ("", "-journal", "-wal", "-shm")]
        self.assertFalse(any(guard._exists(p) for p in self.paths))
        self.addCleanup(self.cleanup)

    def cleanup(self):
        # Exact generated test names only. No scanning or recursive cleanup.
        for path in self.paths[::-1]:
            if guard._exists(path):
                self.assertEqual(path.parent, self.root)
                self.assertTrue(path.name.startswith(self.name))
                self.assertFalse(path.is_junction() or path.is_symlink())
                path.unlink()

    def create(self):
        repo.startup()
        return repo.insert("notes.txt", "txt", "Moon\n\nRiver", [Unit(1,0,4), Unit(2,6,11)])

    def test_schema_settings_and_foreign_keys(self):
        self.create()
        for _ in range(2):
            with repo._session() as db:
                for key, value in [('foreign_keys',1), ('user_version',1),
                                   ('temp_store',2), ('synchronous',2), ('journal_mode','delete')]:
                    self.assertEqual(db.execute("PRAGMA " + key).fetchone(), (value,))
                self.assertEqual(db.getlimit(sqlite3.SQLITE_LIMIT_ATTACHED), 0)
                self.assertEqual({(r[1],r[5]) for r in db.execute("PRAGMA table_list")
                                  if not r[1].startswith("sqlite_")},
                                 {("document",1),("source_unit",1)})
                self.assertTrue(db.execute("SELECT 1 FROM sqlite_schema "
                                           "WHERE name='document_listing'").fetchone())
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO source_unit VALUES('missing',1,0,1,1)")
                for clause in ("state='invalid'", "version=0", "kind='docx'",
                               "canonical_text=NULL", "created_utc=-1", "version='bad'"):
                    with self.assertRaises(sqlite3.IntegrityError):
                        db.execute("UPDATE document SET " + clause)

    def test_duplicate_names_order_and_restart(self):
        with patch.object(repo.time, "time", return_value=123):
            first = self.create()
            second = repo.insert("notes.txt","txt","B",[Unit(1,0,1)])
        newest = repo.insert("notes.txt","txt","C",[Unit(1,0,1)])
        repo.startup()
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(repo.list_documents(),
                         [newest] + sorted([first,second], key=lambda x:x.id))
        self.assertEqual(repo.read(first.id).text, "Moon\n\nRiver")
        self.assertEqual(repo.read(second.id).text, "B")
        self.assertNotIn("notes",repr(first))
        self.assertNotIn("Moon",repr(repo.read(first.id)))

    def test_unicode_spans_and_unreadable_pages(self):
        first = self.create()
        text = "🌕ok🌕ok"
        units = (Unit(1,0,3),Unit(2,3,3,False),Unit(3,3,6))
        doc = repo.insert("map.pdf","pdf",text,units)
        self.assertEqual(repo.read(doc.id).units,units)
        self.assertEqual(repo.resolve(doc.id,1,3,3,6,"🌕ok"),"🌕ok")
        for params in [(doc.id,1,3,0,3,"🌕ok"), (doc.id,1,2,3,3,""),
                       (doc.id,1,1,0,4,"🌕ok🌕"), (doc.id,2,1,0,3,"🌕ok"),
                       (doc.id,1,1,0,3,"bad"), (first.id,1,1,0,3,"🌕ok")]:
            with self.assertRaises(RepositoryError):
                repo.resolve(*params)

    def test_reject_invalid_units_and_names(self):
        repo.startup()
        for units in [[],[Unit(0,0,4)],[Unit(1,-1,4)],[Unit(1,0,5)],
                      [Unit(1,0,4,False)],[Unit(1,0,3)],
                      [Unit(1,0,3),Unit(2,2,4)],[Unit(1,0,1),Unit(3,1,4)],
                      [Unit(1,0,2),Unit(2,3,4)],[Unit(1,0,0),Unit(2,0,4)]]:
            with self.assertRaises(RepositoryError):
                repo.insert("x.pdf","pdf","abcd",units)
        for text in ("A\n\nB","A\rB","  ","A\0","x"*30001):
            with self.assertRaises(RepositoryError):
                repo.insert("x.txt","txt",text,[Unit(1,0,len(text))])
        for name in ("../x.txt","a:b.txt","NUL.txt","x.pdf","x\n.txt"):
            with self.assertRaises(RepositoryError):
                repo.insert(name,"txt","A",[Unit(1,0,1)])
        self.assertEqual(repo.list_documents(),[])

    def test_mid_insert_rollback_and_journal_placement(self):
        first = self.create()
        observed = []
        class FailSecond(sqlite3.Connection):
            def executemany(inner, sql, rows):
                inner.execute(sql,next(rows))
                observed.append(self.paths[1].is_file())
                raise sqlite3.OperationalError("synthetic-sensitive-marker")
        connect = sqlite3.connect
        with patch.object(repo.sqlite3,"connect",side_effect=lambda *a,**kw:
                          connect(*a,**kw,factory=FailSecond)):
            with self.assertRaisesRegex(RepositoryError,"^storage_failure$"):
                repo.insert("n.pdf","pdf","ab",[Unit(1,0,1),Unit(2,1,2)])
        self.assertEqual(observed,[True])
        self.assertEqual(repo.list_documents(),[first])
        self.assertFalse(any(p.exists() for p in self.paths[1:]))

    def test_delete_version_visibility_and_cascade(self):
        doc = self.create()
        repo.finish_delete(doc.id)
        with self.assertRaises(RepositoryError):
            repo.begin_delete(doc.id,2)
        self.assertEqual(repo.list_documents(),[doc])
        repo.begin_delete(doc.id,1)
        self.assertEqual(repo.list_documents(),[])
        with self.assertRaises(RepositoryError):
            repo.read(doc.id)
        with repo._session() as db:
            self.assertEqual(db.execute("SELECT state,version FROM document").fetchone(),
                             ("deleting",2))
        repo.finish_delete(doc.id)
        repo.finish_delete(doc.id)
        with repo._session() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM source_unit").fetchone(),(0,))

    def test_restart_after_deletion_intent(self):
        doc = self.create()
        other = repo.insert("notes.txt","txt","other",[Unit(1,0,5)])
        repo.begin_delete(doc.id,1)
        repo.startup()
        repo.startup()
        self.assertEqual(repo.list_documents(),[other])
        with repo._session() as db:
            self.assertEqual(db.execute("SELECT document_id FROM source_unit").fetchall(),
                             [(other.id,)])

    def test_interrupted_migration_and_retry(self):
        def interrupt(db):
            self.assertEqual(db.execute("SELECT count(*) FROM sqlite_schema "
                                        "WHERE type='table'").fetchone(),(2,))
            raise sqlite3.OperationalError("interrupt")
        with patch.object(repo,"_integrity",side_effect=interrupt):
            with self.assertRaises(RepositoryError):
                repo.startup()
        self.assertFalse(self.path.exists())
        repo.startup()
        self.assertEqual(repo.list_documents(),[])

    def test_transactional_ddl_rollback(self):
        stage = "init-" + uuid.uuid4().hex + ".sqlite3"
        with guard.database_file(stage, create=True) as path:
            self.addCleanup(path.unlink)
            with closing(repo._connect(path)) as db:
                with patch.object(repo,"_integrity",side_effect=InterruptedError):
                    with self.assertRaises(InterruptedError):
                        repo._migrate_new(db)
                self.assertFalse(db.in_transaction)
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(0,))
                self.assertEqual(db.execute("SELECT count(*) FROM sqlite_schema").fetchone(),(0,))
                repo._migrate_new(db)
                repo._check_version(db)

    def test_destination_appears_during_initialization(self):
        migrate = repo._migrate_new

        def race(db):
            migrate(db)
            with self.path.open("xb") as f:
                f.write(b"unrelated synthetic data")

        with patch.object(repo, "_migrate_new", side_effect=race):
            with self.assertRaisesRegex(RepositoryError,"store_exists"):
                repo.startup()
        self.assertEqual(self.path.read_bytes(), b"unrelated synthetic data")

    def test_unrecognized_journal_preserved(self):
        self.create()
        before = self.path.read_bytes()
        for data in (b"test", bytes(512)):
            self.paths[1].write_bytes(data)
            with patch.object(repo.sqlite3, "connect") as conn:
                with self.assertRaisesRegex(RepositoryError,"unknown_journal"):
                    repo.startup()
                conn.assert_not_called()
            self.assertEqual(self.paths[1].read_bytes(),data)
            self.assertEqual(self.path.read_bytes(),before)

    def test_bad_database_names_and_direct_creation(self):
        for name in ("..\\escape.sqlite3","C:\\escape.db","x:stream","learnora.sqlite3"):
            with self.assertRaisesRegex(guard.StorageDenied,"invalid_identifier"):
                with guard.database_file(name,create=True):
                    self.fail("Unexpected file creation")

    def assert_unchanged(self):
        before = self.path.read_bytes()
        with self.assertRaises(RepositoryError):
            repo.startup()
        self.assertEqual(before,self.path.read_bytes())

    def test_empty_foreign_and_corrupt_never_reset(self):
        self.path.touch(exist_ok=False)
        self.assert_unchanged()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("CREATE TABLE other(value)")
        self.assert_unchanged()
        self.path.write_bytes(b"synthetic invalid header")
        self.assert_unchanged()

    def test_version_mismatch_never_downgraded(self):
        self.create()
        for value in (2,0):
            with closing(sqlite3.connect(self.path)) as db:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("PRAGMA user_version="+str(value))
            self.assert_unchanged()

    def test_unexpected_schema_same_version(self):
        self.create()
        with repo._session() as db:
            db.execute("CREATE VIEW unexpected AS SELECT 1")
        self.assert_unchanged()

    def test_invalid_row_blocks_restart(self):
        self.create()
        with repo._session() as db:
            db.execute("UPDATE source_unit SET end_cp=45 WHERE ordinal=2")
        self.assert_unchanged()

    def test_missing_store_not_created_by_read(self):
        with self.assertRaises(RepositoryError):
            repo.list_documents()
        self.assertFalse(self.path.exists())

    def test_reject_wal_shm_or_orphan_journal_before_connect(self):
        for artifact in self.paths[1:]:
            artifact.write_bytes(b"marker")
            with patch.object(repo.sqlite3,"connect") as conn:
                with self.assertRaises(guard.StorageDenied):
                    repo.startup()
                conn.assert_not_called()
            self.assertFalse(self.path.exists())
            self.assertEqual(artifact.read_bytes(),b"marker")
            artifact.unlink()

    def test_real_hardlinks_database_and_journal(self):
        self.create()
        alias = self.paths[1]
        os.link(self.path,alias)
        with patch.object(repo.sqlite3,"connect") as conn:
            with self.assertRaisesRegex(guard.StorageDenied,"link_unsafe"):
                repo.startup()
            conn.assert_not_called()
        alias.unlink()
        extra = self.path.with_suffix(".alias")
        os.link(self.path,extra)
        try:
            with self.assertRaisesRegex(guard.StorageDenied,"link_unsafe"):
                repo.list_documents()
        finally:
            extra.unlink()

    def test_reparse_database_path(self):
        target = self.root / (self.name+"-target")
        target.mkdir()
        self.addCleanup(target.rmdir)
        powershell("New-Item -ItemType Junction -Path $env:LINK -Target $env:DEST | Out-Null",
                   LINK=self.path, DEST=target)
        self.addCleanup(self.path.rmdir)
        with patch.object(repo.sqlite3,"connect") as conn:
            with self.assertRaises(guard.StorageDenied):
                repo.startup()
            conn.assert_not_called()
        self.assertEqual(list(target.iterdir()),[])

    def test_shared_acl_rejected_before_sqlite(self):
        self.path.touch(exist_ok=False)
        powershell("""
            $acl = Get-Acl -LiteralPath $env:CHILD
            $sid = [Security.Principal.SecurityIdentifier]::new('S-1-1-0')
            $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($sid,'Read','Allow'))
            Set-Acl -LiteralPath $env:CHILD -AclObject $acl
        """, CHILD=self.path)
        with patch.object(repo.sqlite3,"connect") as conn:
            with self.assertRaisesRegex(guard.StorageDenied,"acl_shared"):
                repo.startup()
            conn.assert_not_called()

    def test_guard_failure_before_creation(self):
        with patch.object(guard,"_sync_roots",return_value=None):
            with self.assertRaises(guard.StorageDenied):
                repo.startup()
        self.assertFalse(self.path.exists())

    def test_crash_recovery_with_real_journal(self):
        doc = self.create()
        child = """
import os, sys
from backend.app.storage import repository as r
r._NAME = sys.argv[1]
with r._session() as db:
    db.execute('PRAGMA cache_size=1')
    db.execute('BEGIN IMMEDIATE')
    db.execute("UPDATE document SET canonical_text=?",('x'*29000,))
    os._exit(37)
"""
        result = subprocess.run([sys.executable,"-B","-c",child,self.name],
                                cwd=guard._REPOSITORY,timeout=20,capture_output=True)
        self.assertEqual(result.returncode,37)
        self.assertTrue(self.paths[1].exists())
        repo.startup()
        self.assertEqual(repo.read(doc.id).text,"Moon\n\nRiver")
        self.assertFalse(self.paths[1].exists())
