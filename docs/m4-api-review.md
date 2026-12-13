# M4 local service review

## Baseline and policy decisions before implementation

13 December 2026 · Existing Windows Python 3.13.7 environment, FastAPI 0.168.0 and Uvicorn 0.56.0. Git master had no commits. Existing untracked groups were .gitignore, AGENTS.md, backend/, docs/ and scripts/. backend/app/ contained documents/ and storage/. Tests contained the three earlier suites and fixtures/. No M4 modules existed. Use standard-library HTTP clients for live loopback tests. No httpx installation needed.

| File | Pre-change SHA-256 |
| --- | --- |
| docs/progress.md | 4E0E6233E6DEBF0597ECD3C478E1659135B0F94FBABE0D9BAC4365EC50BEE0B5 |
| docs/api-design.md | 3EA084AD21FD4E09BF7D2ECE0BB8B586E184D334BC1BED588F08085ADA7F950F |
| backend/requirements.txt | F531F35373673C4C49DE41BE2DF432B28A73548BFEEA89075DC46292DC286236 |
| backend/app/storage/guard.py | C29F36FEF8C1AB31FC6EC1809AA2C11639AF20099B14E579476C64DC356A1627 |

### M4 decisions

- Adopt the [session contract](api-design.md#boundary-and-session). Default to one worker on http://127.0.0.1:8000. Pin Host and Origin to that listener. No aliases, forwarding headers, wildcard CORS or Vite origin yet. Bootstrap requires POST, the exact origin, same-origin Fetch Metadata and the bootstrap header. Reissue one 256-bit secret per launch. End the session on shutdown or restart, without a separate idle timeout. Require a bearer secret elsewhere. This protects the browser boundary, not against same-account software forging browser headers.
- All four M4 routes take **zero body bytes** and no query parameters. Authenticate before reading bodies. Finalize 16 KiB per JSON request and a separate 16 KiB multipart framing allowance for future body-bearing routes, independent of 5 MiB file bytes. Enforce those limits again on actual streamed bytes when those routes exist. No upload or AI route in M4.
- One heavy slot, no queued backlog. Keep at most 32 terminal records for five minutes from completion on a monotonic clock. Reject new work at capacity until expiry rather than silently dropping retained jobs. Cap serialized results at 1 MiB each. Purge on access and periodically during idle time. Invalidate sooner on stale source, unsafe storage or shutdown. No persistent history, automatic retries or partial results.
- Use the [architecture](system-architecture.md) startup ordering. Check the private root and run M2 recovery before allowing work. Tests substitute only synthetic stores. Report limited readiness until the inference adapter can verify its prerequisites in a later milestone. Never infer privacy acceptance from service status.

## Delivered boundary

The [FastAPI entry point](../backend/app/main.py) runs with `backend/.venv/Scripts/python.exe -B -m backend.app.main` from the project root. That command starts M2 recovery or initialization in the normal verified root. For repeatable synthetic verification use the test command below instead. No normal application database was needed for testing.

Only POST /session, GET /readiness, GET /operations/{opId} and POST /operations/{opId}/cancel exist under /api/v1. No submission, document, frontend, OpenAPI or inference route. Uvicorn disables access logs, proxy-header interpretation and WebSockets. The [session boundary](../backend/app/session.py) checks the peer, local listener, single exact Host and origin policy before reading any request body. Mutation requests require Origin. Bootstrap additionally requires same-origin Fetch Metadata and the custom header. GET without Origin requires same-origin Fetch Metadata. API responses prohibit caching and referrer disclosure.

The [coordinator](../backend/app/operations.py) serializes admission, cancellation, commit entry, invalidation and publication under one lock. The trusted task runs outside the lock. A task must honor cancellation, complete cleanup and call begin_commit before irreversible work. Cancellation loses after that barrier. A cancellation accepted first keeps the slot occupied through cleanup and suppresses late results. Cleanup exceptions produce safe failed records. Document-scoped results are checked against M2 versions before publication and return. Unsafe storage clears volatile results, stops cancellable work and latches blocked until restart.

## Actual verification

Run the [tests](../backend/tests/test_operations.py) from the project root with the existing private root and regular Windows user. They bind an ephemeral IPv4 loopback port and substitute unique synthetic M2 database names. No credentials, private documents or response bodies are stored as evidence.

```powershell
backend/.venv/Scripts/python.exe -B -u -m unittest backend.tests.test_operations backend.tests.test_guard backend.tests.test_repository backend.tests.test_extract
```

Initial M4 run passed 14/14 in 2.716 s. After extending stale import checks, listener validation and cancellation tests, the combined run passed **68/68 in 42.190 s** (M4 17, M1 14, M2 23, M3 14). No failures, errors or skips. Matching disposable storage artifacts counted zero before and after. The duration measures the suite, not service latency.

| Test group | Expected and observed outcome |
| --- | --- |
| TC-NFR-01-02 | Live IPv4 loopback requests succeeded. The configured server bound to 127.0.0.1, the synthetic non-loopback peer was refused and only four routes were registered. No permissive CORS response. |
| TC-NFR-02-08 | Failed startup remained blocked. Simulated loss of sync assurance during a launch returned 503 on private status and cleared cached operations. Verified storage with no inference integration reported limited mode. |
| TC-NFR-03-04 | Missing, wrong and previous-launch tokens returned 401. Exact origin, host, duplicate security headers, cross-site metadata, forwarded headers and preflight checks rejected invalid requests. Same-launch bootstrap was stable. Restart rotated both values. |
| TC-NFR-03-05 | Query and body probes were rejected, including the 16 KiB boundary and one byte over. Error shapes used fixed messages and opaque request IDs. Injected private markers and credentials were absent from captured console diagnostics and errors. |
| TC-NFR-04-02 | M4 has no external task submission or document execution path. The document route returned 404. Malicious document behavior beyond the M3 regressions remains a later integration check. |
| TC-NFR-05-06 | Six competing submissions admitted one task. Three simultaneous status reads returned consistent progress. Tested queued cancellation, repeated requests, both commit orderings, cleanup failure, late completion, capacity, oversized results, exact expiry, idle purge and shutdown. |
| TC-NFR-05-07 | Version changes before and after publication, explicit invalidation and an actual synthetic deletion intent suppressed stale results. Confirmed cancellation returned 200, ongoing cancellation 202 and post-commit cancellation 409. |

## Change record and rollback

Added the following files and this review. Updated only the milestone status, review items and blockers in [progress](progress.md). No edits to the API design, dependency pins, storage or extraction modules.

| Tested file | SHA-256 |
| --- | --- |
| backend/app/main.py | 438DD5F47E75E6A952B64D6F59EA643D06C60E757526728F00138087F4541100 |
| backend/app/session.py | DD7A199EA35997967E6319C2EECF53F58BDE44E1D32AF0575300867ADAEAD87A |
| backend/app/operations.py | 2F13362167F4569AF8AA2854DA083F9375A6AF686CC9E48408689737658EA444 |
| backend/tests/test_operations.py | B2ADDAD1003513C31FB61C086AD8E01C49A76794EE259F8729A55505E1006536 |

If a regression appears, stop only the owned service, verify worker termination and discard launch credentials and in-memory work. Revert the four additions and M4 documentation delta against the baseline. Preserve the private root, schema, existing records and unrelated work. Re-run M1–M3 with synthetic fixtures before a forward fix.

### Limits

The coordinator bounds retained results and active task count. It cannot forcibly terminate arbitrary Python task code. Shutdown signals cooperative tasks and waits up to two seconds. The existing bounded parser must be integrated separately. Real browser Fetch Metadata, future streaming limits, storage write tracing, DNS and scoped network isolation were not verified. Tests used constructed HTTP headers. Native software in the same user account can imitate browser headers. No persistent operation history or retry logic was added. Full privacy and AI acceptance remain pending.
