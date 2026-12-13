# M8 frontend library and reader review

## Baseline and approval

M7 is approved for synthetic-data development only. Its frozen evaluation remains in [the M7 review](m7-inference-review.md): twice-repeated SRS results, fresh holdout 6/7 supported answers and 1/7 false rejection. Context accounting and privacy limitations remain open. The working tree already contained uncommitted M7 work at M8 start. M8 changed only `frontend/`, the fixed development Origin allowance in `backend/app/session.py`, this review and `progress.md`.

## Dependencies and implementation

Node 24.18.0 and npm 11.16.0 were present. `package.json` pins React 18.3.1, React DOM 18.3.1 and Vite 5.4.21. These are the only frontend dependencies. No font, icon, telemetry, analytics or cloud package was added. The existing offline npm cache contained some tarballs but no usable React package metadata. `npm install --offline --ignore-scripts --no-audit --no-fund` failed `ENOTCACHED`. No lockfile or production build could be produced; this is not an accepted runnable M8 build.

New files: `frontend/package.json`, `index.html`, `vite.config.js`, `src/client/api.js`, `src/main.jsx`, `src/ui/App.jsx`, `src/style.css`. The UI includes a responsive library, import validation and transfer bytes, operation polling/cancellation, document selection and source-unit reader, deletion confirmation/recovery wording, readiness states and pending privacy warning. It keeps tokens and private data in memory and uses relative URLs, no-store requests, bearer authorization and per-document ETags. The fixed Vite proxy uses loopback port 8000. The backend now accepts the exact local development Origin `http://127.0.0.1:5173` alongside the application Origin; Host, peer, server, Fetch Metadata and bearer checks remain. Live verification is pending.

Upload cancellation is offered only after 202 and while the operation is cancellable. A stopped transfer may still have server work, so the UI requests a library refresh before retry. The reader converts backend Unicode code-point boundaries to JavaScript string indexes and shows blank PDF units. Deletion clears selected text immediately and announces success only after the operation succeeds. M9 study tools are not implemented.

## Verification and requirement traceability

Build/configuration: M8 working tree, versions above, backend Python 3.13.7 venv. Synthetic data only. Expected browser fixtures: PDF and TXT, duplicate names, supplementary Unicode, invalid format/content, exact and over-limit sizes. No private fixture was used.

| Test ID | Requirements | Expected | Actual/status |
| --- | --- | --- | --- |
| TC-FR-01-08 | FR-01 | Import PDF/TXT, duplicate names, restart and reopen | Blocked: dependencies unavailable; browser not run. |
| TC-FR-02-08 | FR-02 | Reject invalid content/type and over-limit files with feedback | Blocked: browser not run; backend M5 checks remain. |
| TC-FR-03-08 | FR-03 | Correct pages, paragraphs, blank-page warning and Unicode offsets | Blocked: browser not run; source conversion implemented. |
| TC-FR-07-08 | FR-07 | Cancel sends no delete; confirmation waits for final cleanup | Blocked: browser not run. |
| TC-NFR-02-08 | NFR-02 | Confined writes and cleanup through browser upload | Blocked: scoped tracing unavailable. |
| TC-NFR-03-08 | NFR-03 | Exact Origin/Host and no private marker in URL, storage, cache or diagnostics | Blocked: browser/security inspection unavailable. |
| TC-NFR-05-08 | NFR-05 | 60-second intake deadline and supported cancellation races | Blocked: browser not run; backend deadline remains 60 seconds. |
| TC-NFR-01-08 | NFR-01 | Local production build and loopback proxy | Blocked: build unavailable. |
| TC-REG-08 | M1–M7 | 106 passing tests | Failed in current environment: 106 ran, 4 failures and 49 errors, chiefly storage `missing_store` and `create_denied`; no regression conclusion. |

## Limitations and rollback

M8 remains pending verification. Obtain pinned packages and generate a lockfile in an authorized offline-compatible environment. Run the production build and actual Chrome/Edge session with synthetic files. Check real Origin/Host/Fetch Metadata and security headers, upload deadline, cancellation/lost replies, stale ETag, keyboard focus, 320 px and 200% layout, browser persistence and diagnostics. Re-run the 106 backend tests with the approved storage root. M7 accuracy and context limitations, scoped network/DNS isolation, independent scoring and privacy acceptance remain open.

To roll back M8, stop Vite; remove only the new `frontend/` files and generated directories after checking resolved paths; revert only the M8 development Origin addition in `backend/app/session.py`; remove the M8 progress entry. Preserve all pre-existing M7 work, its frozen evaluation and backend records. Do not roll back a database for UI work.
