# V1 final release checklist — review hold

Status on 14 December 2026: **release approval is blocked**. M11 automated and synthetic live evidence is in [M11 final verification](m11-final-verification.md). No private data is authorized.

| Gate | Status | Closure evidence needed |
| --- | --- | --- |
| Frozen model quality, twice | Automated pass (10/10, 5/5 twice); **AI-assisted worksheet only** | Independent human reviewer must complete the blank worksheets and negative control in [m11-human-review-instructions.md](m11-human-review-instructions.md) against [m11-human-review-evidence.json](m11-human-review-evidence.json). **Independent human approval remains pending.** |
| Fresh unseen quality | Automated pass (10/10, 5/5 post-fix) | False-rejection fixes verified (`0` false rejections, `16/16` valid citations). Human confirmation of unseen claims remains part of final review. |
| Context accounting | Verified (pre-flight bound + live proof) | `ollama.budget_check` (`<= 3,584` UTF-8 bytes) + byte-fallback BPE proof + live `num_ctx=512` truncation check + worst-case `2,959 <= 3,584` test (`test_study.py`). |
| Offline and external activity | Partially verified (standard-user audit pass; elevated ETW pending) | `m11_privacy_audit.py` verified `0` backend non-loopback calls (`76` connects to `127.0.0.1`) and Chrome host-resolver offline isolation. Run two-terminal elevated monitoring (`scripts/verify-offline-isolation.ps1 -Execute` as Admin + `m11_privacy_audit.py` as standard user; `-Cleanup` for recovery) if required. |
| Storage and private markers | Partially verified (audit pass; freelist noted) | `0` out-of-root backend writes, `0` `%TEMP%`/sidecar/Chrome-profile markers, `0` logical SQLite rows; raw SQLite freelist bytes noted per SRS logical-delete scope. Kernel file ETW requires elevated session above. |
| Launcher and regression | Pass (post-fix) | `111/111` backend tests, `4/4` frontend unit tests, `12/12` launcher checks. Restart any pre-existing port-8000 backend instance before testing. |
| Native accessibility | Pending one user-assisted session | Complete the single Narrator + Windows Contrast checklist below once on the final candidate. |
| SRS traceability | Conditional | Complete independent human grounding sign-off, native accessibility session, and elevated offline trace (if required), then grant release approval. |

## One final native accessibility session

Use a standard-user Windows session with Narrator and a Windows Contrast theme on the final candidate. Record date, Windows build, browser, app build, pass/fail and issue for each item. Do not infer a pass from Chrome emulation.

1. With Narrator, launch via Desktop shortcut; confirm startup feedback, synthetic-only/privacy warning, Library and Import button are announced and reachable by keyboard.
2. Open Import; Tab and Shift+Tab through the dialog, choose a synthetic TXT, cancel once, then import. Confirm focus returns logically and progress/error text is announced.
3. Open the reader; navigate page/paragraph controls and Reader/Summary/Ask tabs using Tab and arrows. Verify focus stays visible at first and last source units.
4. Generate summary, ask a question, open a citation, hear the cited passage and use Return to point. Verify coverage, uncertainty, cancellation and recovery messages are announced.
5. Open deletion confirmation, cancel once, then confirm on the synthetic document. Verify dialog focus, return focus and completion announcement.
6. Enable Windows Contrast theme and repeat Library, reader, study, dialogs, focus and error states. At 200% text and a 320 px viewport, check reflow, readable labels and no hidden controls.

Record any failures in the M11 report. Do not request repeated sessions for the same unchanged candidate. Keep release on hold until required gates have evidence and review approval.
