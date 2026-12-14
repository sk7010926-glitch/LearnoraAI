# V1 final release checklist — review hold

Status on 14 December 2026: **release approval is blocked**. M11 automated and synthetic live evidence is in [M11 final verification](m11-final-verification.md). No private data is authorized.

| Gate | Status | Closure evidence needed |
| --- | --- | --- |
| Frozen model quality, twice | Automated pass | Independent reviewer must score complete factual claims and cited support against the frozen key, including wrong-date negative control. |
| Fresh unseen quality | Automated 8/10 with two false rejections | Review false rejections, claim support and uncertainty on the unseen set; accept or fix with unchanged frozen thresholds. |
| Context accounting | Unverified | Establish exact rendered prompt token fit before inference or an equally reliable proof that the server did not silently truncate; rerun long/adversarial probes. |
| Offline and external activity | Unverified | In an authorized isolated environment, run complete launcher/import/study/missing-model/cancel/delete/restart with external network disabled and capture attempted outbound connections and DNS for browser, backend, Ollama and launcher. No Codex connectivity changes. |
| Storage and private markers | Unverified | Process-scoped file-write trace for private root, system temp, SQLite sidecars, browser cache/profile, crash and restart; scan unique synthetic markers in logs, URLs, persistent browser stores and error bodies. Check unregistered sync paths. |
| Launcher and regression | Pass in M10/M11 | Preserve actual results and rerun only if release candidate changes. |
| Native accessibility | Not run | Complete the single checklist below once on the final candidate. |
| SRS traceability | Conditional | Resolve every unverified NFR-01/02/03/05/06 item in the M11 table, then obtain explicit release approval. |

## One final native accessibility session

Use a standard-user Windows session with Narrator and a Windows Contrast theme on the final candidate. Record date, Windows build, browser, app build, pass/fail and issue for each item. Do not infer a pass from Chrome emulation.

1. With Narrator, launch via Desktop shortcut; confirm startup feedback, synthetic-only/privacy warning, Library and Import button are announced and reachable by keyboard.
2. Open Import; Tab and Shift+Tab through the dialog, choose a synthetic TXT, cancel once, then import. Confirm focus returns logically and progress/error text is announced.
3. Open the reader; navigate page/paragraph controls and Reader/Summary/Ask tabs using Tab and arrows. Verify focus stays visible at first and last source units.
4. Generate summary, ask a question, open a citation, hear the cited passage and use Return to point. Verify coverage, uncertainty, cancellation and recovery messages are announced.
5. Open deletion confirmation, cancel once, then confirm on the synthetic document. Verify dialog focus, return focus and completion announcement.
6. Enable Windows Contrast theme and repeat Library, reader, study, dialogs, focus and error states. At 200% text and a 320 px viewport, check reflow, readable labels and no hidden controls.

Record any failures in the M11 report. Do not request repeated sessions for the same unchanged candidate. Keep release on hold until required gates have evidence and review approval.
