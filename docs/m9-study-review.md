# M9 AI Study Workspace review

## Baseline and scope

The user conditionally approved M8 for **synthetic-data development only** on 14 December 2026 and authorized M9. Git HEAD remained `a72145b`; the uncommitted M8 continuation is recorded in [M8 review](m8-frontend-review.md). M9 changes `frontend/src/ui/App.jsx`, `frontend/src/style.css`, `frontend/tests/browser.mjs`, and adds `frontend/src/study/evidence.js`, `frontend/src/study/StudyWorkspace.jsx`, `frontend/tests/study.test.mjs`, and `frontend/tests/study-browser.mjs`. M8 date fixes and their tests remain distinct in the working tree. No backend, model, prompt, dependency pin, lockfile, architecture, or frozen evaluation fixture changed.

## Implementation and behavior

The existing reader now hosts Summary and Ask beside the source at the approved approximately 60:40 desktop split. Narrow layouts show one workspace view at a time. Summary starts only after **Generate summary**; Ask uses a labelled multiline question with blank-input feedback and Ctrl+Enter. The UI sends the reader ETag and the question only in the JSON body through the existing in-memory, no-store, loopback client. It polls accepted jobs, shows the server stage, offers cancellation only when the operation is cancellable, reports slow work without an ETA, and distinguishes failed inference from an uncertain completed result.

The UI displays only backend checked excerpts. Before a citation becomes clickable, it checks document ID, version, readable unit, Unicode code-point bounds and exact excerpt against the active reader text. The cited span is highlighted and focused in the reader; **Return to point** restores focus to its source control. Coverage appears before results, with reviewed, omitted and unreadable ranges. “All readable text reviewed” is withheld unless coverage exactly spans every readable unit and no unit is unreadable. Supported results with no valid point are withheld. Tool switches, document switches and session changes invalidate pending replies and request cancellation when available. Question text and study state remain in memory only.

The existing privacy-pending and synthetic-only wording remains visible. Missing local inference leaves reading available. No unverified model prose, cloud asset, persistent browser state or new runtime dependency was added.

## Verification and traceability

| Check | Requirements | Result |
| --- | --- | --- |
| Targeted frontend checks | FR-03–FR-06 | 4/4 passed: Unix date regression, exact emoji citation, foreign/invalid source rejection and conservative coverage. |
| Targeted backend study suite | FR-04–FR-06, NFR-05–NFR-06 | 10 run: 9 passed and one existing live Ollama skip; backend source validation and operation policies remain unchanged. |
| Synthetic Chrome M9 flow | FR-04–FR-06, NFR-03–NFR-06 | Passed: real local synthetic import and session, intercepted deterministic study responses, summary, running stage, clickable citation and focus return, blank question, uncertain answer, cancelled stale switch-away-and-back, 320 CSS px reflow at default and 200% base text, forced-colors emulation, Arrow key tab navigation, loopback requests and empty browser storage. Intercepted responses verify UI integration; they are **not** a live model quality result. |
| Existing Chrome M8 flow | FR-01–FR-03, FR-07 | Reader, import, duplicate names, keyboard route, deletion and privacy regression rerun on the M9 candidate. |
| Frontend production build | NFR-01, NFR-05 | Passed with pinned React 18.3.1 and Vite 7.3.8. No dependency change. |
| Full backend regression | M1–M7 and M9 integration boundary | 108 run in 96.968 s: 107 passed, one existing live Ollama skip. No backend files changed. |

The browser tests use only synthetic document text and owned loopback services. The M9 study response interception deliberately avoids a model download; the local Ollama app is unavailable in this environment. The previously verified M7 evaluation remains the AI evidence baseline and its accuracy and end-to-end context-accounting limitations remain open. M9 does not establish independent AI scoring, production quality or privacy acceptance.

## Outstanding checks and review gate

Carry native Narrator reader and study navigation, Windows Contrast theme, native 320 px and 200% text checks, process-scoped file/network/DNS tracing, browser cache/crash inspection, unregistered sync review, independent AI scoring and end-to-end performance into M11. No manual result is inferred from Chrome emulation. The packaged same-origin launch belongs to M10. Private documents remain prohibited until explicit privacy acceptance.

M9 is submitted for conditional synthetic-data development review only. This record does not approve M9 or authorize M10.

**Subsequent decision, 14 December 2026:** The user conditionally approved M9 for synthetic-data development only and authorized M10. The M11 deferrals and synthetic-only restriction remain in force. The preceding candidate wording records the state before that decision.
