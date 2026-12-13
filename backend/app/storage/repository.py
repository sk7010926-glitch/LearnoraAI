"""V1 storage only. Never accept file paths, SQL or database names from clients."""
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass, field

from . import guard
from .migrations import v001

_NAME = "learnora.sqlite3"
_LOCK = threading.RLock()
MAX_CODE_POINTS = 30_000
_JOURNAL_MAGIC = bytes.fromhex("d9d505f920a163d7")


class RepositoryError(RuntimeError):
    """Stable codes only. Never forward native database exceptions to clients."""


def _require(test, code="invalid_document"):
    if not test:
        raise RepositoryError(code)


@dataclass(frozen=True)
class Unit:
    ordinal: int
    start_cp: int
    end_cp: int
    readable: bool = True


@dataclass(frozen=True)
class Document:
    id: str
    version: int
    display_name: str = field(repr=False)
    kind: str
    created_utc: int


@dataclass(frozen=True)
class Reader:
    document: Document
    text: str = field(repr=False)
    units: tuple[Unit, ...]


def validate_source_map(name, kind, text, units):
    _require(kind in ("pdf", "txt") and isinstance(name, str)
             and name.lower().endswith("." + kind) and name[:-4].strip()
             and not os.path.isreserved(name)
             and not re.search(r'[/\\:\x00-\x1f]', name))
    _require(isinstance(text, str) and text.strip() and "\0" not in text and "\r" not in text)
    pos = 0
    readable = False
    for i, unit in enumerate(units, 1):
        _require(isinstance(unit, Unit) and type(unit.readable) is bool
                 and all(type(x) is int for x in (unit.ordinal, unit.start_cp, unit.end_cp))
                 and unit.ordinal == i and pos <= unit.start_cp <= unit.end_cp <= len(text))
        part = text[unit.start_cp:unit.end_cp]
        _require(bool(part.strip()) == unit.readable)
        if kind == "pdf":
            _require(unit.start_cp == pos)
        else:
            gap = text[pos:unit.start_cp]
            _require(unit.readable and not gap.strip() and (i == 1 or gap.count("\n") >= 2)
                     and not re.search(r"\n[^\S\n]*\n", part))
        readable |= unit.readable
        pos = unit.end_cp
    _require(readable and (pos == len(text) if kind == "pdf" else not text[pos:].strip()))


def _connect(path, *, readonly=False):
    mode = "ro&immutable=1" if readonly else "rw"
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True,
                         isolation_level=None, timeout=1, cached_statements=0)
    try:
        db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
        db.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        for option, value in (("foreign_keys", 1), ("temp_store", 2), ("synchronous", 2)):
            db.execute(f"PRAGMA {option}={value}")
            _require(db.execute(f"PRAGMA {option}").fetchone() == (value,), "unsafe_config")
        _require(db.execute("PRAGMA journal_mode").fetchone() == ("delete",), "unsafe_journal")
        return db
    except BaseException:
        db.close()
        raise


@contextmanager
def _transaction(db, write=True):
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        db.execute("COMMIT")
    finally:
        if db.in_transaction:
            db.execute("ROLLBACK")


def _schema(db):
    rows = db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL")
    _require(sorted(row[0] for row in rows) == sorted(v001.SCHEMA), "unknown_schema")


def _integrity(db):
    _require(db.execute("PRAGMA integrity_check(1)").fetchone() == ("ok",)
             and db.execute("PRAGMA foreign_key_check").fetchone() is None, "invalid_store")


def _migrate_new(db):
    with _transaction(db):
        _require(db.execute("PRAGMA user_version").fetchone() == (0,)
                 and db.execute("SELECT 1 FROM sqlite_schema").fetchone() is None,
                 "unknown_schema")
        for statement in v001.SCHEMA:
            db.execute(statement)
        _schema(db)
        _integrity(db)
        db.execute(f"PRAGMA application_id={v001.APPLICATION_ID}")
        db.execute(f"PRAGMA user_version={v001.VERSION}")


def _check_version(db):
    _require(db.execute("PRAGMA application_id").fetchone() == (v001.APPLICATION_ID,),
             "unknown_store")
    _require(db.execute("PRAGMA user_version").fetchone() == (v001.VERSION,),
             "unsupported_version")
    _schema(db)


def _preflight(path):
    # Do not let SQLite attempt recovery or create WAL files for foreign stores.
    with path.open("rb") as f:
        header = f.read(100)
    _require(len(header) == 100 and header[:16] == b"SQLite format 3\0"
             and header[18:20] == b"\x01\x01"
             and int.from_bytes(header[68:72], "big") == v001.APPLICATION_ID,
             "unknown_store")
    _require(int.from_bytes(header[60:64], "big") == v001.VERSION, "unsupported_version")
    journal = path.with_name(path.name + "-journal")
    if guard._exists(journal):
        # No ATTACH or super-journals. Preserve unrecognized files for review.
        with journal.open("rb") as f:
            record = f.read(28)
            sector = int.from_bytes(record[20:24], "big")
            page = int.from_bytes(record[24:28], "big")
            _require(record[:8] in (_JOURNAL_MAGIC, bytes(8))
                     and 512 <= sector <= 65536 and sector & (sector-1) == 0
                     and page == int.from_bytes(header[16:18], "big")
                     and f.seek(0, os.SEEK_END) >= sector, "unknown_journal")
            f.seek(-8, os.SEEK_END)
            _require(f.read(8) != _JOURNAL_MAGIC, "unknown_journal")
    with closing(_connect(path, readonly=True)) as db:
        _check_version(db)


def _initialize(root):
    # Windows rename never replaces an existing destination. A failed first
    # migration cannot publish a partial schema, even on process interruption.
    stage = "init-" + uuid.uuid4().hex + ".sqlite3"
    identity = None
    try:
        with guard.database_file(stage, create=True) as path:
            identity = path.stat()
            with closing(_connect(path)) as db:
                _migrate_new(db)
                _check_version(db)
        with guard.database_file(_NAME) as existing:
            _require(existing is None, "store_exists")
            _require(os.path.samestat(identity, path.stat()), "file_changed")
            os.rename(path, root / _NAME)
    finally:
        if identity is not None and guard._exists(root / stage):
            with guard.database_file(stage) as owned:
                _require(owned and os.path.samestat(identity, owned.stat()), "file_changed")
            owned.unlink()


@contextmanager
def _session(*, startup=False):
    try:
        with _LOCK:
            if startup:
                with guard.database_file(_NAME) as existing:
                    if existing is None:
                        with guard.checked_root() as root:
                            _initialize(root)
            with guard.database_file(_NAME) as path:
                _require(path is not None, "missing_store")
                _preflight(path)
                with closing(_connect(path)) as db:
                    _check_version(db)
                    yield db
    except (sqlite3.Error, OSError, UnicodeError, OverflowError):
        raise RepositoryError("storage_failure") from None


_COLUMNS = "id,version,display_name,kind,created_utc"


def storage_available():
    """Never inspect a transient rollback journal during another local transaction."""
    with _LOCK, guard.database_file(_NAME) as path:
        return path is not None


def _units(db, doc_id):
    rows = db.execute("SELECT ordinal,start_cp,end_cp,readable FROM source_unit "
                      "WHERE document_id=? ORDER BY ordinal", (doc_id,))
    return tuple(Unit(n, start, end, bool(flag)) for n, start, end, flag in rows)


def startup():
    """Run before workers start. Only V1 text and units need durable cleanup."""
    with _session(startup=True) as db, _transaction(db):
        _integrity(db)
        for doc_id, name, kind, text in db.execute(
                "SELECT id,display_name,kind,canonical_text FROM document"):
            validate_source_map(name, kind, text, _units(db, doc_id))
        db.execute("DELETE FROM document WHERE state='deleting'")


def insert(name, kind, text, units):
    _require(isinstance(text, str) and len(text) <= MAX_CODE_POINTS, "text_limit")
    units = tuple(units)
    validate_source_map(name, kind, text, units)
    doc = Document(str(uuid.uuid4()), 1, name, kind, int(time.time()))
    with _session() as db, _transaction(db):
        db.execute("INSERT INTO document VALUES(?,?,?,?,?,'ready',?)",
                   (doc.id, doc.version, name, kind, doc.created_utc, text))
        db.executemany("INSERT INTO source_unit VALUES(?,?,?,?,?)",
                       ((doc.id, u.ordinal, u.start_cp, u.end_cp, u.readable) for u in units))
    return doc


def list_documents():
    with _session() as db:
        rows = db.execute(f"SELECT {_COLUMNS} FROM document WHERE state='ready' "
                          "ORDER BY created_utc DESC,id")
        return [Document(*row) for row in rows]


def read(doc_id):
    with _session() as db, _transaction(db, write=False):
        row = db.execute(f"SELECT {_COLUMNS},canonical_text FROM document "
                         "WHERE id=? AND state='ready'", (doc_id,)).fetchone()
        _require(row, "unavailable")
        doc = Document(*row[:5])
        units = _units(db, doc_id)
        validate_source_map(doc.display_name, doc.kind, row[5], units)
        return Reader(doc, row[5], units)


def resolve(doc_id, version, ordinal, start, end, excerpt):
    reader = read(doc_id)
    _require(all(type(x) is int for x in (version, ordinal, start, end))
             and reader.document.version == version and 1 <= ordinal <= len(reader.units),
             "invalid_source")
    unit = reader.units[ordinal - 1]
    _require(unit.readable and unit.start_cp <= start < end <= unit.end_cp
             and reader.text[start:end] == excerpt and excerpt.strip(), "invalid_source")
    return reader.text[start:end]


def begin_delete(doc_id, version):
    """Call only after confirmation. Hide and invalidate before quiescing workers."""
    _require(type(version) is int and version > 0, "stale_document")
    with _session() as db, _transaction(db):
        changed = db.execute("UPDATE document SET state='deleting',version=version+1 "
                             "WHERE id=? AND version=? AND state='ready'", (doc_id, version))
        _require(changed.rowcount == 1, "stale_document")


def finish_delete(doc_id):
    """Idempotent after worker cleanup. Never delete a ready document."""
    with _session() as db, _transaction(db):
        db.execute("DELETE FROM document WHERE id=? AND state='deleting'", (doc_id,))
