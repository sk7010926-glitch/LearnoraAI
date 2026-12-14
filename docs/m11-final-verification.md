# M11 final integration and release verification — 14 December 2026

## Scope and build

User approval for M10 permits **synthetic-data development only**. Git HEAD is `a72145b`; M8–M10 work remains uncommitted in the shared tree. M11 adds live synthetic evaluation, cancellation, resource and Chrome checks, plus a bounded operation-history correction in `backend/app/operations.py` and its test. No dependency, model, prompt, schema, upload limit or security boundary changed. Production frontend is the existing pinned build. Ollama 0.40.22 served pinned `gemma3:1b` digest `97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c`, context 4096, output allowance 512, temperature 0 and seed 42.

## Defect and regression

The first frozen run passed, but the second hit `busy` on two uncertainty cases and both summaries; the fresh import was then rejected. Completed jobs occupied all 32 operation-history slots despite no active worker. The coordinator now frees the oldest **already delivered terminal** status under capacity pressure while retaining undisclosed results. Status polling marks a terminal result delivered. The history remains bounded. Under sustained pressure, a previously read result may expire before five minutes; this is a known limitation, and no persistent study result is assumed. The targeted 17 operation tests pass, including undelivered-capacity and delivered-slot reuse. The failed first attempt remains evidence, not part of the passing rerun.

## Live workflow and quality

`scripts/benchmarks/m11_evaluate.py` verified the frozen PDF/TXT fixture SHA-256 hashes against `docs/benchmark-results.md`, then used the production API and actual local model. Both frozen runs used the fixed question order and answer key; fresh inputs were constructed separately. Each run imported, read and deleted its synthetic documents. Citation checks require selected document/version, readable unit, in-range code-point span and exact excerpt. Automated factual support checks compare expected answer text with the cited excerpt; **independent human review of complete claim meaning remains unverified**.

| Run | Supported answers | Uncertainty | Valid citations | Summary key facts (PDF, TXT) | Retrieval top 1 / top 5 | False rejection | Unsupported claims by automated check | Errors |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| Frozen 1 | 10/10 | 5/5 | 16/16 | 3/3, 3/3 | 10/10, 10/10 | 0 | 0 | 0 |
| Frozen 2 | 10/10 | 5/5 | 16/16 | 3/3, 3/3 | 10/10, 10/10 | 0 | 0 | 0 |
| Fresh unseen | 8/10 | 5/5 | 14/14 | 3/3, 3/3 | 10/10, 10/10 | 2 | 0 | 0 |

The fresh PDF was 1,378 bytes (`1c8a819d2de0dd97c9f3a94d715a80d57ce98ff22f24208c1ae5fbf9ff78324a`); the long TXT was 14,162 bytes and code points (`1552322c3eef6c1e4bdd8a1e861d640691c9ef5ade9408414aab98b73ee56c9d`). One false rejection concerned the curator's seven maps; another concerned the shared room in a document with conflicting meeting days. Retrieval found the expected excerpt at rank 1 in both cases, so these are selection/validation limitations, not retrieval misses. All 15 Q&A results in each frozen run and 14/15 fresh results disclosed partial coverage. None of these automated counts establishes semantic grounding by itself.

The packaged Chrome test with real inference passed synthetic TXT import, reader, summary, citation focus/return, Q&A, deletion, empty browser storage and 18 same-origin requests. A live long-document summary was cancelled: HTTP 202, terminal `cancelled`, no result, source still readable. A separate synthetic document reopened with exact text after launcher restart and was deleted. A repeated launcher call reported the existing ready app. Final Exit closed both loopback listeners because this launch owned the Ollama instance; M10 separately verified preserving a reused Ollama process. M10's deterministic 12 launcher checks passed again. Missing-model, missing-binary, occupied-port and failure recovery remain simulated M10 evidence; no installed component was removed for M11.

## Timing and resources

One launcher shortcut readiness sample: 34.925 seconds. After the readiness-wait correction, the controller reported “ready on loopback.” Frozen Q&A medians: 0.669 and 0.679 seconds; the first frozen question took 7.153 seconds. Frozen summary medians: 1.040 and 1.461 seconds. Fresh Q&A median: 0.735 seconds; long TXT summary: 21.104 seconds. A separate representative 14k-character workload took 21.992 seconds for summary and 0.720 seconds for Q&A. At one-second sampling over 21 samples, combined Python/Ollama/llama-server peak RSS was 929 MiB, peak app/model CPU 11.7% of total system capacity, peak system CPU 49.2%, peak GPU utilization 89%, peak VRAM use 947 MiB. These are observed samples, not guaranteed ceilings; no fixed response-time target is specified. Backend full regression measured 5 MiB PDF extraction at 1.534 seconds and 29.21 MiB worker commit peak, and 30k TXT at 0.245 seconds and 14.66 MiB.

## Privacy, context and accessibility

**Passed, scoped observations:** Current listeners for ports 8000 and 11434 were only `127.0.0.1`. Current established connections owned by their listener PIDs were loopback. Production Chrome made only local requests, received `no-store` API responses and restrictive CSP, and had zero local/session storage entries. A marker scan of the M11 Chrome profile found zero files containing the two test strings; that generated profile was then removed. Private root inspection after live work found `learnora.sqlite3` and an older M2 test database under `%LOCALAPPDATA%\LearnoraAI`, no files in its `tmp` folder and no SQLite sidecars. The M11 synthetic documents were deleted. M1–M5 fail-closed storage, origin, traversal, cleanup and negative-input tests remain passing regression evidence. An older, pre-M11 Ollama benchmark log was present in system TEMP; its 13 December timestamp is outside this run and it was not attributed to the launcher.

**Unverified release checks:** No authorized isolated external-network-offline run or process-scoped attempted connection, DNS and file-write trace was available. Snapshot inspection cannot prove zero outbound attempts, DNS lookups, browser cache/crash writes or all scratch paths. Browser profile disk contents and unregistered sync targets were not comprehensively traced. Native Narrator and Windows Contrast theme were not run; only automated Chrome 320 px reflow, forced-colors emulation, citation keyboard focus and existing M8/M9 browser keyboard checks passed. See the single final native checklist in `docs/release-checklist.md`.

The M7 context safeguard is unchanged: preflight reserves 512 output tokens and compares UTF-8 byte lengths plus 64 template bytes against 3,584; postflight rejects `done_reason=length`, prompt token count plus 512 above 4,096 and actual prompt plus output above 4,096. Regression covers these failures. Ollama 0.40.22 returned 404 for `/api/tokenize` in M7; exact token accounting before inference and proof against silent server truncation remain unverified. No accuracy threshold or context budget was relaxed.

## Requirement traceability

| SRS ID | M11 status and evidence |
| --- | --- |
| FR-01 | Pass — live PDF/TXT production import and read; exact TXT reopen after restart; M5 tests. |
| FR-02 | Pass — M3/M5 full regression invalid classes and exact/over limits; unchanged 5 MiB/30k caps. |
| FR-03 | Pass — M3/M8 source unit and blank-page tests; live citation navigation. |
| FR-04 | Conditional — frozen and fresh summaries met automated key/excerpt checks; independent semantic scoring pending. |
| FR-05 | Conditional — live Q&A and selected-document citation checks passed; independent grounding pending. |
| FR-06 | Conditional — frozen and fresh 5/5 uncertainty; fresh false rejections 2; independent meaning review pending. |
| FR-07 | Pass for logical removal — live cancel/delete/restart and M2/M5 cleanup tests; process-scoped remnant trace pending NFR-02. |
| NFR-01 | Unverified — loopback snapshot and local browser requests passed; external-network-offline and attempted traffic/DNS trace pending. |
| NFR-02 | Unverified — guarded root and scoped file snapshot passed; complete process-scoped writes, browser cache and unregistered sync checks pending. |
| NFR-03 | Unverified — local origin/no-store/empty web storage passed; complete marker trace through logs, cache and errors pending. |
| NFR-04 | Pass in controlled tests — M6/M7 instruction-in-document and output authority tests; scoped live local requests. |
| NFR-05 | Conditional — live progress/cancel/recovery and regression passed; exact preflight token fit proof pending. |
| NFR-06 | Unverified — warning/citations and automated frozen threshold passed; independent human grounding and native source accessibility pending. |

Test evidence: `TC-FR-04-11`/`TC-FR-05-11`/`TC-FR-06-11` are the live frozen and fresh evaluator; `TC-FR-01-11`/`TC-FR-07-11` are Chrome and restart/delete; `TC-NFR-05-11` is cancellation and context regression; `TC-NFR-01-11` through `TC-NFR-03-11` are scoped observations with the pending trace explicitly unverified. Each points to the relevant V1 SRS row. FR-08–FR-12 are outside V1 scope.

## Test disposition and gate

Targeted operation tests: 17/17 pass. Full backend regression: 109 run, 109 passed in 68.285 seconds. Frontend unit checks: 4/4 pass. Launcher decisions: 12/12 pass. Production Chrome live and packaged checks pass. Native Narrator/Contrast and independent human scoring: **not run**. External-network-offline, DNS and process-scoped write tracing: **unverified**. This build is **not ready for release approval**. Synthetic-only restriction and pending privacy indicator remain mandatory. Stop for final review before release.
