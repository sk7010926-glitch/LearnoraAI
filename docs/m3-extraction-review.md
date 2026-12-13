# M3 document extraction review

## Baseline and limits selected before implementation

13 December 2026 · Windows x64 · Python 3.13.7 and pypdf 7.3.1 in the existing environment. Git master has no commits. Existing untracked groups were .gitignore, AGENTS.md, backend/, docs/ and scripts/. Only storage/ existed under backend/app/. Tests contained fixtures/, test_guard.py and test_repository.py. No extraction modules or M3 review existed.

| Baseline file | SHA-256 |
| --- | --- |
| backend/app/storage/repository.py | 3A3FDCB3A7F123D4ECC5EE9564D6015E7C5370C4F2D003B4DD3B7F95C49DCB40 |
| backend/app/storage/guard.py | C29F36FEF8C1AB31FC6EC1809AA2C11639AF20099B14E579476C64DC356A1627 |
| docs/progress.md | 19EE85A354BD4C7F27CB5CA86CFE44459A28DB2A0F25556200F8D33C732D06BD |
| .gitignore | 2278BB3EA8E7A745A92C5575269AC022E79FCAD483EF171997AB9B7A66A56369 |
| backend/requirements.txt | F531F35373673C4C49DE41BE2DF432B28A73548BFEEA89075DC46292DC286236 |

### Provisional extraction policy

- One short-lived parser per request, one at a time. Require a Windows job with a **256 MiB process commit limit** and one active process before sending input. The [earlier parser probe](benchmark-results.md) reached 39.25 MiB working set. The allowance leaves headroom for Python, decoding, PDF objects and temporary buffers. Working set and committed memory are different counters. This is a containment choice, not a capacity guarantee.
- **15 seconds elapsed** including worker launch and parsing. The earlier slowest 30,000-character PDF extraction was under 0.56 seconds. Allow substantial startup and complexity headroom, but stop pathological inputs. Check cancellation at most every 50 ms while waiting and allow up to 2 seconds for termination confirmation. OS scheduling and blocking system calls can extend elapsed time.
- Independently cap original bytes at 5,242,880 and normalized text at 30,000 Unicode code points. Limit the serialized result to 1 MiB to bound parent-side transfer of text and source metadata. Reject overflow explicitly. Never truncate. No OCR, no disk staging and no partial publication. These limits do not bound the parent process, OS caches or total machine memory.

## Delivered changes

- [Extractor](../backend/app/documents/extract.py) accepts a basename, immutable bytes and optional declared media type. It never opens a user file. It checks extension and type, rejects obvious binary content, decodes UTF-8 strictly, consumes an optional initial UTF-8 signature and maps CRLF and CR to LF. No Unicode composition or whitespace trimming changes the canonical text. Blank lines separate TXT paragraphs. PDF page strings are concatenated without synthetic separators. Spans count Unicode code points from zero with an exclusive end. Blank and image-only pages retain physical numbers in unreadable_pages.
- [Windows supervisor](../backend/app/documents/worker.py) uses the existing interpreter and virtual environment package directory. It holds the M1 checked-root lease, allows one worker per parent process and verifies the Windows job limits before sending bytes. The parser receives no filename. Pipe I/O uses memory and a supervised thread. The parent stops the worker on cancellation or timeout, checks process exit and closes pipes and job handles. The parser rejects warning-bearing PDF results conservatively, suppresses parser diagnostics and denies common Python file-write, process and network audit events. Returned diagnostics use fixed codes.
- [Repository](../backend/app/storage/repository.py) exposes its existing limit as MAX_CODE_POINTS and source validation as validate_source_map so extraction and insertion share the same rules. No schema or transaction change. Extraction returns a whole validated result only. Publication remains a separate explicit repository operation.
- [Synthetic tests](../backend/tests/test_extract.py), this record and [progress](progress.md) are the other M3 deliverables. The existing documents/ ignore rule hid both source files. Four narrowly scoped ignore rules admit just these modules. Dummy private, PDF and temporary paths remained ignored. M1 guard and dependency hashes are unchanged.

| Tested file | SHA-256 |
| --- | --- |
| backend/app/documents/extract.py | D9F4B1205CAF4C214EFBE6F149AB8392EC0917D6842DAE33B083FA0231D19D48 |
| backend/app/documents/worker.py | 8C550EC4277466CBFC2FB3BBADF17CEB07A37E9903D221C517A9C7C326365FE5 |
| backend/app/storage/repository.py | 5E447C901BE45C50B975EB9861DE5A33E2A091B00F9F5ACD3E8B46704FA4D4D2 |
| backend/tests/test_extract.py | 2BA087A9C72BE1D02B953A2F57D2FCE0CF5CC5071D3B74BFCABD29561890FBD6 |
| .gitignore | B8AEC8B18EA6744AF7A8A270F6968A5ECBA6023FAF3AD6CCBAA46993A75B2C85 |

## Test evidence

Run from the project root as the regular Windows user with the approved private root. The suite uses synthetic inputs, disposable storage fixtures and unique synthetic database names.

```powershell
backend/.venv/Scripts/python.exe -B -u -m unittest backend.tests.test_extract backend.tests.test_guard backend.tests.test_repository
```

First M3 run passed 11/12. An extensionless name was rejected with invalid_name rather than unsupported. Corrected classification without relaxing rejection. Added worker-result and prelaunch deadline cases. Three targeted checks passed. Final run passed **51/51 in 25.743 seconds** (14 M3, 14 M1 and 23 M2) with no skips, errors or failures. Matching disposable fixture counts before and after were zero.

| Test group | Expected and observed behavior |
| --- | --- |
| TC-FR-02-02 | Rejected unsupported names, traversal, mismatched MIME or content, DOCX, renamed binary, invalid UTF-8, blank input, malformed structure, truncated and encrypted PDFs, zero-page, whitespace-only and image-only PDFs. |
| TC-FR-02-03 | Exact 5 MiB PDF accepted. One additional byte failed before launch. Exact 30,000 normalized code points accepted for TXT and PDF. One extra failed, including the final PDF page. CRLF and multibyte characters were counted after decoding and normalization. |
| TC-FR-03-02 | Verified exact Unicode, emoji, Tamil and combining-character ranges, blank-line separators, blank page 2 and original page 3, and mixed raster and readable pages. Repository round trips preserved text and units. |
| TC-NFR-02-07 | Missing sync assurance blocked launch. Extraction alone published no documents. A late overflow left no row. M2 accepted exactly 30,000 and rejected 30,001. Disposable database and sidecar cleanup passed. |
| TC-NFR-03-03 / TC-NFR-04-01 | Synthetic marker text and markup remained inert. Result representation omitted text. Captured console output was empty and malformed PDF returned a fixed error. |
| TC-NFR-05-05 | Rejected busy, failed job assignment, invalid worker payload, pre-cancel and expired deadline. Live cancellation and timeout stopped the child and closed both pipes. An actual allocation failure under a reduced job cap returned memory_limit. Subsequent valid extractions succeeded. |

### Final single-run measurements

Elapsed time covers guard checks, process startup, pipe exchange and worker cleanup. It excludes fixture generation, final parent map validation and database work. Peak process commit comes from the Windows job counter. These are individual observations on the [assessed PC](feasibility-study.md).

| Synthetic case | Elapsed seconds | Peak commit MiB | Outcome |
| --- | ---: | ---: | --- |
| Exact 5 MiB low-text PDF | 0.403 | 30.30 | Accepted |
| 30,000 ASCII TXT | 0.170 | 14.67 | Accepted |
| 30,000 characters across two PDF pages | 0.517 | 24.07 | Accepted |
| Compressed PDF under 64 KiB with 16 MiB decoded stream | 0.611 | 65.83 | Accepted |
| Same compressed PDF, 40 MiB test cap | 0.527 | 34.25 | Allocation rejected |
| 1,800-page PDF, shortened 0.45 s exchange deadline | 0.560 | 24.16 | Timed out |
| Same workload, cancellation signalled after 0.45 s of exchange | 0.569 | 29.60 | Cancelled |

## Limits and rollback

The timeout test accelerated the deadline and the memory test reduced the cap. Neither exhausts the default policy. Job assignment precedes document transfer, not interpreter creation. A job limits resources, not every filesystem or network capability. Audit hooks are additional controls only. The parent already holds input bytes. A future upload layer must enforce streaming limits before buffering. System-wide file tracing, external isolation and full privacy acceptance remain pending.

Strict pypdf parsing can reject recoverable files and cannot establish perfect rendering or detect every damaged object. Text-only checks cannot identify every binary that also forms plausible UTF-8. An image-only page cannot be interpreted. Unreadable text and unsupported encodings require review. No production performance or AI claims follow from these fixtures.

On regression stop new extraction, close owned workers and preserve the runtime root. Revert only the two M3 source files, M3 test, four ignore exceptions, shared repository symbol renames and M3 documentation delta against this baseline. Retain prior work and all databases. Rerun M1 and M2 synthetic suites. No database downgrade or dependency changes are needed.
