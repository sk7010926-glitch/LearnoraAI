# M1 storage boundary review

## Baseline before implementation

13 December 2026 · Windows x64 · Existing Python 3.13.7 virtual environment. Git master had no commits. Existing untracked entries were .gitignore, AGENTS.md, backend/, docs/ and scripts/. No staging or reset. backend/app/ was empty and backend/tests/ contained only fixtures/. The approved runtime directory existed with a non-inherited full-control rule inheritable by children.

Pre-change SHA-256 values:

- docs/progress.md `9912904EC86E6CCD7C597785AF5AEF7525733BE36E6EB7D0346923171D093EDF`
- docs/implementation-plan.md `497FE08B0D6630AF93070A4354CB96E157DF58CB9B0874B0EC64D9A305A99CC7`
- backend/requirements.txt `F531F35373673C4C49DE41BE2DF432B28A73548BFEEA89075DC46292DC286236`

Planned delta: add this record, backend/app/storage/guard.py and backend/tests/test_guard.py. Update only Phase 4D, current status and blockers in docs/progress.md. No production data or M2 files.

## Actual changes and verification

The [guard](../backend/app/storage/guard.py) and [tests](../backend/tests/test_guard.py) are new. The [progress log](progress.md) records the approval gate. One additional change was necessary. The original .gitignore (SHA-256 9CB6F803D0558533D5D1700F35D0E9B346BC7F4A32B6C1794B0F6C95BDC096D8) hid the guard under storage/. Three rules immediately following storage/ reopen only the source directory, ignore its contents and allow guard.py. Git status showed the source and tests. Dummy temporary, private, SQLite sidecar, generic storage and virtual environment paths remained ignored. No files staged.

Tested SHA-256 values, unchanged after the ignore update:

- guard.py `55A43317673271057A4F21D25F7586289441F34479A3CA17655D257CE4653784`
- test_guard.py `624510BCF5380954297F48087EFC411776E7138E0B11427F84DB8085B14951BA`

Run from the project root with the regular Windows account and the approved Phase 3D directory already present. Use only disposable synthetic fixtures. The tests never change the runtime root ACL.

```powershell
backend/.venv/Scripts/python.exe -B -m unittest -v backend.tests.test_guard
```

Initial permission review timed out before execution. Retry ran 12 tests successfully. After extending Windows temp and sync checks the final suite passed 14/14 in 3.735 seconds with zero failures, errors or skips. Matching scratch files and synthetic fixture directories counted zero before and after. No administrator privileges, installations, model calls or network changes.

| [Requirement](requirements.md) and test group | Expected result and actual observation |
| --- | --- |
| TC-NFR-02-01 · allowed and exception cleanup | Passed 2. Actual owner-only root and child accepted. Synthetic data round-tripped. Creation collision left original content intact. Close removed the owned files on normal and exceptional exits. |
| TC-NFR-02-02 · sync discovery | Passed 3. Injected unreadable registry, absent or empty results and overlapping paths prevented creation. A prior successful verification did not bypass a later refusal. |
| TC-NFR-02-03 · location | Passed 5. Repository, environment temp and Windows temp overlap, indeterminate location, mismatched known folder, missing root and actual junction at root or ancestor denied. No target files created. |
| TC-NFR-02-04 · permissions and failed writes | Passed 3. Real additional list permission on an empty synthetic child denied. Simulated create failure made exactly one attempt inside the root. Forced child ACL rejection closed and removed the new empty file before exposing it. |
| TC-NFR-03-01 · names and diagnostics | Passed 1 identifier test covering traversal, device paths, streams and malformed IDs. The sync group also verified a sensitive marker was absent from rendered exception output and no console diagnostics were emitted. |

## Boundaries and rollback

`checked_root()` holds directory handles during a single operation. Never retain the returned path or append user input. `scratch()` creates only a new exclusive stage file and uses OS delete-on-close, never recursive cleanup. The guard neither provisions nor repairs roots. Missing registry information, zero known sync roots, unresolved paths and ACLs differing from the approved owner-only layout can block otherwise local configurations.

These tests cover the guard on this Windows machine. They do not rule out unregistered sync software, concurrent policy changes, other same-account processes or writes outside the guard by future libraries. Denial checks use direct filesystem assertions and injected failures, not a system-wide write trace. No private inputs. Full NFR-02 and NFR-03 acceptance, offline isolation and application-level logging remain pending.

If a check regresses, stop managed writes and rerun the failing group with synthetic data. Revert only the M1 delta against the recorded baseline. Preserve the existing root, unrelated files and original ignore rules. No M2 repository, migrations or SQLite database were created.
