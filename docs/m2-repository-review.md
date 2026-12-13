# M2 SQLite repository review

## Pre-implementation baseline

13 December 2026 · Windows x64 · Existing Python 3.13.7 environment, built-in SQLite 3.50.4. Git master has no commits. Existing untracked entries are .gitignore, AGENTS.md, backend/, docs/ and scripts/. Storage had only guard.py. Tests had test_guard.py and fixtures/. No repository or migration implementation existed. No staging, reset or backup copies.

| File | Baseline SHA-256 |
| --- | --- |
| backend/app/storage/guard.py | 55A43317673271057A4F21D25F7586289441F34479A3CA17655D257CE4653784 |
| backend/tests/test_guard.py | 624510BCF5380954297F48087EFC411776E7138E0B11427F84DB8085B14951BA |
| docs/progress.md | 704D682E8FC7BA26F3A71108F0B0D02B95560DEB938C74FD8C6CD94CF2676DF6 |
| .gitignore | E9092196164914AB8BBEC8986E0E29D5F3A1C02419BB300EB2DA7C4F91B39F67 |
| docs/database-design.md | 610185FB9A098C16819F5CEBF816C1CDB7E3A00967C3B0B62AE3D74A2AE855FB |
| backend/requirements.txt | F531F35373673C4C49DE41BE2DF432B28A73548BFEEA89075DC46292DC286236 |

## Delivered scope

The [repository](../backend/app/storage/repository.py) uses Python sqlite3, one process-local lock, short transactions and per-operation connections. [Migration 1](../backend/app/storage/migrations/v001.py) defines only DOCUMENT, SOURCE_UNIT and the listing index. Startup validates the application ID, version, schema, integrity, foreign keys and source invariants. A fresh schema is built in a unique private staging file and published by Windows non-replacing rename. Existing empty, unrecognized, older unversioned and newer files are refused. No automatic downgrade or reset.

Call startup before workers begin. Reads never initialize storage. Insert takes normalized text and an ordered sequence of Unit values. Extraction is outside M2. Source resolution checks identity, version, readable unit, absolute code-point bounds and verbatim text. It does not establish factual support. Confirmed deletion first marks and hides the document, then removes it and cascades to units after workers quiesce. Startup completes pending V1 deletions. The future coordinator must enforce confirmation, job invalidation and worker sequencing.

**M1 integration correction.** Scratch files cannot serve as persistent SQLite stores. The [guard](../backend/app/storage/guard.py) now also leases a fixed-name database family under the checked root. It opens existing files without following reparse points, validates resolved handles, inherited owner-only ACLs and single-link counts, and pins the main file against replacement while SQLite uses it. Only unique initialization names permit direct creation. No changes to the original scratch policy or [M1 tests](../backend/tests/test_guard.py).

The database uses rollback journals, full synchronization and in-memory temporary storage. Attached databases are disabled. Existing WAL or SHM files, WAL-mode headers, orphan journals and unrecognized journal headers block opening. A recognized rollback journal must be available for SQLite recovery. The repository first checks the main schema through a read-only immutable connection, then opens the verified existing file in read-write mode without create permission. Every repository connection enables and checks foreign keys.

Other changes: added [repository tests](../backend/tests/test_repository.py), this record and the [progress update](progress.md). Narrow .gitignore exceptions admit only repository.py and migrations/v001.py alongside guard.py. Git checks confirmed database and journal, WAL and SHM names remain ignored. Dependency pins and M1 tests retained their baseline hashes.

| Tested file | SHA-256 |
| --- | --- |
| backend/app/storage/guard.py | C29F36FEF8C1AB31FC6EC1809AA2C11639AF20099B14E579476C64DC356A1627 |
| backend/app/storage/repository.py | 3A3FDCB3A7F123D4ECC5EE9564D6015E7C5370C4F2D003B4DD3B7F95C49DCB40 |
| backend/app/storage/migrations/v001.py | 33C995A272361F1CF13BD9B1A3BC0A00D27647A3138CDDDCA7633471F5CAFA44 |
| backend/tests/test_repository.py | 8D7CB6561B4A777FBD6D39CAF98276EDD538E4D52F98580F1FFB3E15EF7753D0 |
| .gitignore | 2278BB3EA8E7A745A92C5575269AC022E79FCAD483EF171997AB9B7A66A56369 |

## Synthetic evidence

Run from the project root under the normal Windows account with the verified Phase 3D root. Tests substitute unique synthetic database names before calling the repository. No live application database was opened or created by the tests.

```powershell
backend/.venv/Scripts/python.exe -B -m unittest -f backend.tests.test_repository backend.tests.test_guard
```

First run passed 33 tests in 11.767 s. After additional guard and journal checks the final run passed **37/37 in 22.559 s** (23 M2 and 14 M1, no skips, failures or errors). Matching synthetic artifact counts before and after each run were zero. Times measure the test suites, not application performance.

| Test group | Expected and observed result |
| --- | --- |
| TC-FR-01-01 · identity and ordering | Same filenames retained separate IDs and text. Newest first and ID tie-break order survived restart. |
| TC-FR-03-01 · spans | Emoji, repeated text and unreadable page numbering round-tripped. Wrong unit, version, excerpt, gaps, overlap, invalid order and bounds failed. |
| TC-FR-07-01 · deletion | Stale requests and finalization without intent preserved ready rows. Confirmed intent hid the record. Repeated finalization and restart removed dependent units and retained unrelated data. |
| TC-NFR-02-05 · connection and placement | Repeated connections enforced foreign keys, strict types, two tables, listing index, memory temp, full sync and DELETE mode. An actual journal appeared beside the test database during a failed insert. No residual sidecars after rollback. |
| TC-NFR-02-06 · storage denial | Real hard links, junction and additional read ACL, simulated unknown sync, invalid names, unexpected WAL/SHM and orphan or malformed journals were refused. Unknown journal bytes remained unchanged. |
| TC-NFR-03-02 · minimization | Document and reader representations omitted synthetic names and text. Injected native failure returned only a fixed code. No source file paths, model calls or study history were required. |
| TC-NFR-05-04 · interruption and compatibility | Injected mid-insert and DDL failures rolled back. Version stayed zero after interrupted DDL and retry succeeded. A competing destination remained untouched. Empty, foreign, corrupt, incompatible, drifted and invalid-row stores were refused without byte changes. A child process exited mid-write with a real journal. Restart returned committed text and removed the journal. |

## Limits and rollback

This is single-user Windows evidence. Tests sampled journal location and connection settings, not all native file writes. The standard SQLite VFS reopens sidecars by pathname. Journal handles cannot remain pinned while SQLite deletes them. A hostile same-account process racing file or ACL changes is outside the demonstrated boundary. The in-process lock does not coordinate separate application instances. Unknown or inconsistent recovery files require review. An abrupt exit during first initialization can leave an unpublished staging file. Do not infer ownership from its name or auto-delete it. No power-loss, forensic erasure or private-data acceptance claim is made.

If a check regresses, stop storage operations, close owned connections and preserve the database and recovery files together. Revert only the M2 code, ignore exceptions and progress delta against the recorded baseline. The M1-only baseline cannot open a V1 store. Never downgrade it, delete a journal manually, reset the database or restore unverified copies. Reproduce with isolated synthetic names and require a reviewed forward fix before reopening affected data.
