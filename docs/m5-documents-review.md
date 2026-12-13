# M5 document endpoints review

## Baseline before changes

13 December 2026 · Existing Windows virtual environment. Git master has no commits. Untracked groups were .gitignore, AGENTS.md, backend/, docs/ and scripts/. The document folder contained extract.py and worker.py. Four earlier test modules and fixtures existed. No M5 routes, tests or report existed.

| File | Baseline SHA-256 |
| --- | --- |
| backend/app/main.py | 438DD5F47E75E6A952B64D6F59EA643D06C60E757526728F00138087F4541100 |
| backend/app/session.py | DD7A199EA35997967E6319C2EECF53F58BDE44E1D32AF0575300867ADAEAD87A |
| backend/app/operations.py | 2F13362167F4569AF8AA2854DA083F9375A6AF686CC9E48408689737658EA444 |
| backend/tests/test_operations.py | B2ADDAD1003513C31FB61C086AD8E01C49A76794EE259F8729A55505E1006536 |
| backend/app/storage/repository.py | 5E447C901BE45C50B975EB9861DE5A33E2A091B00F9F5ACD3E8B46704FA4D4D2 |
| backend/app/storage/guard.py | C29F36FEF8C1AB31FC6EC1809AA2C11639AF20099B14E579476C64DC356A1627 |
| backend/app/documents/extract.py | D9F4B1205CAF4C214EFBE6F149AB8392EC0917D6842DAE33B083FA0231D19D48 |
| backend/app/documents/worker.py | 8C550EC4277466CBFC2FB3BBADF17CEB07A37E9903D221C517A9C7C326365FE5 |
| docs/progress.md | 17B9D4E292729585FD581E4457B84DBA802D60BB6EDDD24C35562254E38632CC |
| .gitignore | B8AEC8B18EA6744AF7A8A270F6968A5ECBA6023FAF3AD6CCBAA46993A75B2C85 |
| backend/requirements.txt | F531F35373673C4C49DE41BE2DF432B28A73548BFEEA89075DC46292DC286236 |

## Implementation and integration decisions

The [document routes](../backend/app/documents/routes.py) implement POST and GET /api/v1/documents plus GET and DELETE /api/v1/documents/{id}. They reuse the [M3 worker](m3-extraction-review.md), [M2 repository](database-design.md) and existing [operation contract](api-design.md). No inference, document indexing, new tables or frontend code.

- [Session checks](../backend/app/session.py) authorize the upload before any application body read. Only this POST accepts a body and chunked transfer. Reject ambiguous length and transfer headers, duplicate critical fields, content encodings and query parameters. [FastAPI](../backend/app/main.py) checks storage readiness and leaves the upload stream untouched for the handler.
- Reserve the single heavy slot, then hold the M1 root lease through intake. Use python-multipart 0.0.34 raw callbacks into a bounded bytearray. No FastAPI file parameters, form parsing, automatic spooling or filename-based file access. Require one file part named file, a UTF-8 basename, standard quoted disposition parameters and a supported type. Reject additional parts, incomplete closing delimiters, misleading lengths and trailing data.
- Enforce 5,242,880 file bytes independently of 16,384 multipart overhead bytes, including delimiters and part headers. Transport chunk framing is outside those counts. Provisional 60-second intake deadline bounds slot occupation by stalled transfers. Transfer interruption releases the reservation. An accepted operation can outlive a lost response. Reconcile by refreshing the library before retrying. Never automatically resubmit.
- [Operations](../backend/app/operations.py) accepts the completed upload under the same reservation. The worker rechecks storage, validates text and returns the complete source map. Only then can the commit barrier admit one atomic insert. Cancel before the barrier discards late output. After the barrier cancellation returns 409. Warnings retain unreadable page ordinals.
- Readers return canonical text, absolute Unicode code-point ranges and a strong version ETag. Deletion requires a canonical UUIDv4, explicit confirmation and a single exact quoted positive version. The coordinator admits deletion only after durable intent, invalidates linked results, waits for affected work to stop and completes cascading removal. Unrelated busy work can return 409. If cleanup fails the record stays hidden for M2 recovery. Never treat list absence as proof of removal.
- The [repository](../backend/app/storage/repository.py) now serializes the readiness file check with its existing lock. This prevents a guard probe from racing the creation or disappearance of the rollback journal. No ACL, link or sidecar checks were removed. No schema change.

## Synthetic execution record

Run from the project root in the existing Windows environment. The [M5 tests](../backend/tests/test_documents.py) reuse the disposable server and database fixture from the [M4 tests](../backend/tests/test_operations.py). The M4 route assertion now verifies all eight approved method/path pairs. No ordinary application database or private documents were used.

```powershell
backend/.venv/Scripts/python.exe -B -u -m unittest backend.tests.test_documents backend.tests.test_operations backend.tests.test_guard backend.tests.test_repository backend.tests.test_extract
```

1. Initial M5 run stopped at test eight. A simulated guard denial left the shared launch blocked and the exact-limit test received 503. Isolated denial scenarios in separate launches. The subsequent M4/M5 run passed 30 tests.
2. The first full run reported nine failures and one error in 82 tests after polling latched storage blocked during import. The repository lock now protects the readiness probe. Added a regression that holds a real write transaction with its journal present and verifies readiness waits for the transaction to finish.
3. Final run passed **83/83 in 48.277 seconds**, with 15 M5, 17 M4, 14 M1, 23 M2 and 14 M3 tests. No failures, errors or skips. Matching runtime test artifacts counted zero before and after. Suite duration is not a throughput measurement.

| Test group | Expected behavior and observed result |
| --- | --- |
| TC-FR-01-02 | Live loopback uploads accepted PDF and TXT. Identical names yielded distinct IDs. Listing returned metadata only. Reopening after service startup returned identical text and units. |
| TC-FR-02-04 | Chunked transfer without Content-Length, split delimiters and exact simultaneous byte and framing limits succeeded. A single excess byte in either budget failed. Malformed, repeated, wrong-name and additional parts, path components, unsupported types and MIME mismatches were refused. |
| TC-FR-02-05 | Invalid encoding, binary, encrypted, corrupt and late text overflow produced safe failure records with no result and no publication. |
| TC-FR-03-03 | Emoji, CRLF and paragraph breaks mapped exactly. Blank PDF page 2 retained its warning and page 3 retained its original ordinal and range. |
| TC-FR-07-02 | Missing confirmation, stale, weak, wildcard, unquoted and absent preconditions could not delete. Confirmed removal invalidated import results, preserved synthetic original bytes and prevented cancellation after intent. |
| TC-FR-07-03 | A controlled active task could not publish late output during deletion. Failure before intent preserved the ready record. Failure after intent returned cleanup_failed, hid the record and left durable state that startup recovered with its units removed. |
| TC-NFR-02-09 | Storage denial prevented parser construction. A live Expect request received 503 before 100 Continue. An exact-limit transfer succeeded with spooled and named temporary-file constructors blocked. No file-backed multipart object is used. |
| TC-NFR-03-06 | Missing credentials blocked import, list, read and delete. Synthetic sensitive markers were absent in captured output and failed operation payloads. Git ignored dummy private files while admitting routes.py. |
| TC-NFR-05-08 | Mid-transfer disconnect released capacity without a record. Concurrent uploads received 409. Cancellation stopped the real worker and closed its pipes. A delayed result could not publish after cancellation. A commit already in progress could not be cancelled. |
| TC-NFR-05-09 | Concurrent readiness waited during a live SQLite journal transaction and then reported ready storage. |

## Changed files and rollback

Added routes.py, test_documents.py and this record. Updated the files below, plus [progress](progress.md). The single new ignore exception permits only the routes source. The dependency manifest retained its baseline hash.

| Tested file | SHA-256 |
| --- | --- |
| backend/app/documents/routes.py | 4A2AB09FD33574F61E60614B65900AD98F5202B20B71CDDD8B8021E7194195C3 |
| backend/app/main.py | 34C2C6F7ADAC9544AFA07CA491E101EBFEA018EA2D5E7AC2B4B39F088AD5C11E |
| backend/app/session.py | E72CEC2061BDB5393DE735CEDECEC9F81F901B6CC35567379A8CB2485FEB3BAE |
| backend/app/operations.py | E7B4FE1C5625E63BFC1FA2394F9C259A71C2F24AE19A9C1D3E912036588AD751 |
| backend/app/storage/repository.py | 38DCD72CA027A3EA62439454844F313AA29A8E8BC4525121CDFDA2315E524138 |
| backend/tests/test_documents.py | 9AD2A76A468CE417E8CD501AFF82C091CAA9D3F4946B95B5735E383FCDED2244 |
| backend/tests/test_operations.py | 798DBA6DB8D3FF81AD30EB83044832C1A50C248BE9450F8C3BCEBDCCE18F5270 |
| .gitignore | D57AB8CCCB2D136955F08BB02EEE64DD101628E9B048B2D7418666714A7D308C |

To roll back, stop accepting uploads, quiesce workers and close the owned service. Preserve the private store and its recovery files. Revert only the M5 additions and edits to the baseline above. Do not reverse committed imports, reset the database or manually remove journals. Rerun M1–M4 against disposable fixtures before reopening.

## Remaining boundaries

The multipart profile intentionally accepts the single browser-style file format only. The 60-second transfer policy needs real-browser validation. Buffer copies and OS networking memory add to file bytes. Clearing a buffer is not a forensic erasure guarantee. Constructor interception, callback review and artifact counts are not system-wide write tracing. Native temporary paths, malicious same-account changes, offline isolation, DNS and browser persistence remain unverified. The deletion race used a controlled internal task. No study endpoints exist. Continue synthetic-only use.
