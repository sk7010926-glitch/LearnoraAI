# Learnora AI — Local REST design

Phase 4B · Proposed V1 contract, no endpoints implemented

React communicates only with FastAPI on the local application origin. FastAPI owns [SQLite access](database-design.md) and the local Ollama adapter. Preserve the [architecture](system-architecture.md), zero-cost stack and [technical decisions](technical-decisions.md). No external URL inputs, remote calls, paid services or inference fallback. Production quality and privacy checks remain open.

## Boundary and session

- Bind only to 127.0.0.1. Use the configured port and exact Host allowlist. Serve built assets and API from one origin. Development uses the fixed local Vite proxy with its expected origin and host explicitly configured. Reject external forwarding headers, unrelated origins and untrusted hosts. No wildcard CORS or external redirects.
- Bootstrap with a same-origin POST carrying `X-Learnora-Bootstrap: 1`. Require the exact Origin and same-origin Fetch Metadata. Return a random 256-bit per-launch bearer secret. Store it only in UI memory. Reissue the same secret only through the protected bootstrap during that launch. Rotate on restart. No cookies, query tokens, persistent browser storage or secret-bearing links.
- All other operations require `Authorization: Bearer <secret>`. Require exact Origin for mutations. For GET, reject a mismatched or null Origin and require same-origin Fetch Metadata when Origin is absent. Validate before reading private bodies. Reject cross-origin preflight. These controls address browser-origin attacks. Local processes with the user's privileges remain a trust boundary.
- Use HTTP only on the local loopback interface. Return `Cache-Control: no-store` on all API responses, disable referrer leakage and restrict UI connections and assets to the application origin. No service-worker caching of private data. Escape all text. Generated output cannot choose links, paths, commands or tools.
- Only opaque IDs appear in route parameters. No query strings. Keep filenames, document text, questions, answers, prompts, tokens and paths out of URLs, access logs, exceptions and telemetry. Disable request, response and header dumps across the launcher, development proxy, API and model service. Diagnostic events contain only route templates, status codes, durations and random correlation IDs. Verify with synthetic markers.

## V1 routes

All routes use the prefix `/api/v1`. Requests and responses are UTF-8 JSON unless noted. Empty means no body. Reject unexpected fields and invalid types. IDs are random UUIDv4 strings. Response object names below refer to the shapes in this document.

| Method and path | Request | Success |
| --- | --- | --- |
| POST /session | Empty, bootstrap header | 200 `{token, launchId}` where launchId is a public random generation ID. |
| GET /readiness | Empty | 200 `{mode, storage, inference, reasons}` with safe status codes only. |
| POST /documents | Multipart with one file part named file | 202 Operation of kind import. Validate the upload stream before accepting the job. |
| GET /documents | Empty | 200 `{documents: Document[]}` for ready documents only, newest first. |
| GET /documents/{id} | Empty | 200 Reader plus strong ETag containing the quoted decimal document version. |
| POST /documents/{id}/summaries | Empty, If-Match | 202 Operation of kind summary. |
| POST /documents/{id}/questions | `{question: string}`, If-Match | 202 Operation of kind question. |
| DELETE /documents/{id} | Empty, If-Match, `X-Confirm-Delete: yes` after UI confirmation | 202 Operation of kind delete after durable deletion intent. Declining confirmation sends no request. |
| GET /operations/{opId} | Empty | 200 Operation, including a result only when successful and still valid. |
| POST /operations/{opId}/cancel | Empty | 202 while cancelling, 200 if already cancelled. A completed commit or confirmed deletion returns 409. |

**Readiness.** Mode is starting, ready, limited or blocked. Storage is checking, ready or blocked. Inference is checking, ready or unavailable. Reasons is an array of fixed codes. Allow session and readiness checks during recovery. Never expose private data with unsafe storage. Safe storage plus unavailable inference allows import, reading and deletion. Require a verified local-only service and expected model digest for AI work. Report an unavailable model without pulling it. Readiness is operational status, separate from privacy certification.

**Input limits.** Enforce [FR-02 and FR-03](requirements.md#v1--private-document-study) on the backend. Reserve the import slot and verify storage before parsing multipart or spooling. Count raw file bytes while streaming even without Content-Length. Accept at most 5,242,880 file bytes and 30,000 normalized extracted code points provisionally. Bound multipart metadata separately so an exact-limit file remains eligible. Accept one matching PDF or UTF-8 TXT only. Reject path components, control characters, invalid content and unsupported inputs. Do not trust extensions or declared MIME alone.

Reject blank questions without invoking Ollama. Proposed transport safeguards are 16 KiB per JSON body and 16 KiB multipart overhead, subject to boundary tests. Independently check rendered token fit for each window, including all framing and a 512-token output reserve within 4,096 tokens. Return guidance if no usable evidence fits with the question. Never silently trim the question. Only backend configuration selects model, prompt and budgets.

## Response shapes

The following notation uses braces for objects, brackets for arrays and a question mark for an optional field. Integers are nonnegative unless constrained further. Unknown enum values are errors.

| Shape | Fields and meaning |
| --- | --- |
| Document | `{id, version, displayName, kind, createdUtc}`. Positive integer version, private basename string, pdf or txt, Unix seconds. |
| Reader | `{document: Document, text: string, units: Unit[], warnings: Warning[]}`. Normalized canonical text, ordered units and safe warning codes. |
| Unit | `{ordinal, startCp, endCp, readable}`. Positive page or paragraph number, absolute code point bounds and boolean readability. |
| Warning | `{code, ordinal?}`. For example, an unreadable PDF page retains its original ordinal. |
| Range | `{ordinal, startCp, endCp}`. Half-open absolute bounds as defined in the [source map](database-design.md#source-and-citation-integrity). |
| Citation | `{documentId, version, range: Range, excerpt: string}`. The excerpt equals the exact selected source slice. The client opens it locally only after checking document and version. |
| Coverage | `{partial: boolean, reviewed: Range[], omitted: Range[], unreadable: integer[]}`. Merge overlaps per unit. Distinguish scanned search terms from passages actually reviewed. Flag partial when text was omitted or pages unreadable. |
| StudyResult | `{outcome, points: Citation[], coverage: Coverage, reason?, aiWarning: true}`. Outcome is supported or uncertain. Reason is a safe code described below. |
| Operation | `{id, launchId, kind, documentId?, version?, state, stage, completed, total?, cancellable, warnings: Warning[], result?, error?}`. Document ID and starting version apply to document-scoped work. No import ID is published before commit. |
| Error | `{code, message, retryable: boolean, requestId}`. A fixed code, safe corrective text, retry hint and opaque diagnostic ID. Never echo rejected values or native exception details. |

For a supported summary, return one to five distinct **verbatim cited extracts**. For a supported question return one or more directly supporting extracts. The UI displays the excerpt itself and the page or paragraph reference. No unchecked model prose. Validate structured selections, source bounds and version, subject, relation, qualifications and conflicting evidence before release. Do not infer factual support from an ID alone.

If nothing qualifies, return a successful StudyResult with uncertain outcome, empty points and a reason such as missing_evidence, ambiguous, conflicting or insufficient_coverage. Explain what cannot be established using the active question or task and reviewed ranges. Withhold invalid points even when other points survive. Disclose partial coverage, enable excerpt inspection and show the AI accuracy warning. Inference transport failure is an error, not evidence of absence.

## Progress, concurrency and errors

1. Start with one heavy operation at a time. Reserve capacity before upload or inference. Reject conflicting submissions with 409 busy. Allow status, cancellation and safe reads. Confirmed deletion of the active document takes priority and invalidates its work. A second unrelated deletion may wait for idle capacity.
2. A 202 response carries the operation ID. Poll status about once per second while active. During upload the client reports sent bytes. Server stages include validating, extracting, indexing, selecting, verifying, committing and cleaning. Counters refer to completed bytes, pages or windows within the current stage. When the total is unknown use indeterminate progress. A slow notice is not a failure.
3. State moves from queued to running, then succeeded or failed. Accepted cancellation moves queued or running work to cancelling and then cancelled after cleanup, or failed if cleanup fails. Discard incomplete model output and stop worker activity. Coordinate cancellation and the commit barrier under one lock. After the barrier, cancellable is false. Apply the [provisional timeout policy](system-architecture.md#private-storage-cancellation-and-recovery). Do not automatically replay mutations after a disconnect.
4. For success, import returns `{document: Document}`, study returns StudyResult and delete returns `{deleted: true}`. A failed job has only Error in its error field. Cancelled jobs expose no result. Status reads use HTTP 200 even when the job failed. Keep terminal jobs in launch memory for a proposed five minutes, then purge. Clear private results sooner on deletion, invalidation or shutdown. A missing or expired job returns 404. After restart refresh the library to reconcile committed changes.
5. Send the reader ETag in If-Match for study and deletion. Validate before work and recheck ready state and version before publishing or returning study data. Deletion suppresses old study and import results immediately. The UI accepts only the current launch, operation ID, selected document version and local selection generation. Increment that generation on every change, including switching away and back. Ignore late replies, clear prior displays and cancel superseded work when possible. Deletion status remains readable without exposing deleted content.

| HTTP status before job acceptance | Safe response category |
| --- | --- |
| 400 / 415 / 422 | Malformed request, unsupported type or invalid content, blank question or exceeded extracted-text or context budget. |
| 401 / 403 / 404 | Invalid session, forbidden origin or confirmation, unavailable document or operation. Do not expose whether a foreign resource exists. |
| 409 / 412 / 428 | Busy or noncancellable, stale version, missing precondition. Refresh before retry. |
| 413 | File or transport limit exceeded. |
| 500 / 503 / 507 | Unexpected failure, unavailable storage or inference, or insufficient disk capacity. |

Immediate failures return `{error: Error}`. Map validation discovered after acceptance, timeouts, parser failures, memory pressure and storage errors to the same safe codes inside failed operations. Preserve prior records. Roll back and clean transient state according to the [transaction design](database-design.md#transactions-and-recovery). A pending deletion remains hidden until cleanup succeeds.

## Requirement-to-design traceability

Use the [SRS test IDs and acceptance checks](requirements.md#verification-and-traceability) and [architecture verification map](system-architecture.md#requirement-ownership-and-planned-verification). This table assigns design coverage, not test passes. Later releases have no V1 routes or tables.

| ID | Data and interface responsibility | Verification focus |
| --- | --- | --- |
| FR-01 | DOCUMENT, import, list and reader | Reopen both formats by display name after restart. |
| FR-02 | Import guard, extraction and atomic publication | Invalid fixtures, both independent boundaries and cleanup. |
| FR-03 | SOURCE_UNIT, Reader and Warning | Preserve unreadable pages and TXT paragraph offsets. |
| FR-04 | Summary operation, Citation and Coverage | Verbatim key points, fact coverage and forced partial ranges. |
| FR-05 | Question operation and versioned source resolution | Blank input, conflicting documents and exact excerpt navigation. |
| FR-06 | Evidence checks and uncertain StudyResult | Wrong claims with valid labels, missing IDs, conflicts and abstention. |
| FR-07 | Confirmed delete, invalidation and cascades | Cancel before confirmation, interrupted cleanup and unchanged original. |
| FR-08 | V2 quiz selection, grading and item evidence | Three distinct choices, supported keys, scores and cited explanations. |
| FR-09 | V2 unique attempts and graded items | Duplicate submission and exact cumulative weak-topic boundary. |
| FR-10 | V2 missed-source joins and revision view | Weakest first, cited missed passages and practice fallback. |
| FR-11 | V2 per-document aggregate reads | Empty, persisted and post-deletion totals. |
| FR-12 | V3 independent assignment operations | Title, valid local due date, overdue transitions and persistence. |
| NFR-01 | Loopback boundary, local assets and readiness | Isolated startup, DNS, attempted connections and missing model. |
| NFR-02 | Storage guard, staging, journal and recovery | Unsafe roots, all file writes and interrupted cleanup. |
| NFR-03 | Session, origin, opaque IDs and safe errors | Cross-origin denial, traversal, synthetic markers in logs and caches. |
| NFR-04 | Escaped reader and constrained inference | Embedded commands, links and scripts have no authority. |
| NFR-05 | Operation states, budget, cancellation and rollback | Inject timeouts and storage failures, verify stale-result rejection. |
| NFR-06 | Warning, source navigation and evaluation harness | Independent citation and grounding scores on repeated fixed cases. |

**Review gates.** Verify browser header behavior in both startup modes, token accounting, parser containment, journal placement, interruption races and measured timeouts. Retain the original quality criteria. Production AI acceptance, scoped offline isolation and application-level privacy verification remain pending.
