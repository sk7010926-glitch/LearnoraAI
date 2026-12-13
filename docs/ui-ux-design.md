# Learnora AI — UI and interaction design

Phase 4C · Design proposal for one student on Windows · No interface implemented

The primary task is to read a document and check a study result against its source without losing one's place. The [SRS](requirements.md) sets acceptance criteria. The [architecture](system-architecture.md), [source map](database-design.md) and [REST contract](api-design.md) govern behavior. All examples below use synthetic content.

## Navigation and user flows

Start in **Library**. Opening a document creates a **Study** workspace with a persistent reader and two tools, **Summary** and **Ask**. Choose a tool without starting inference. Return to Library to switch documents. Import and deletion use dialogs. Connection, storage and operation messages stay in context. No account, chat history or separate dashboard in V1.

| Goal | Path and focus destination |
| --- | --- |
| Start studying | Launch → check readiness → Library → Import document → choose one file → Import → processing → open the committed reader at its heading. |
| Review an extract | Open document → Summary → Generate summary → review coverage and extracts → activate citation → focus source → Return to point. |
| Check a fact | Ask → enter question → Ask document → inspect evidence or uncertainty → return to question to refine it. |
| Stop work | Cancel while available → wait for confirmation → return to the initiating control. Preserve the selected document and unsent question while the session is valid. |
| Remove a document | Reader → Delete document → Cancel returns focus to trigger, or confirm → clear affected views → wait for cleanup → Library. |

V2 would add Practice and Revision in Study, and a top-level Dashboard. V3 would add Assignments beside Library. Do not render these destinations, disabled placeholders or empty navigation rails in V1.

## Low-fidelity wireframes

Brackets indicate controls. Sample names appear only in the local UI. Use a simple wordmark, quiet canvas, white reading surface and a single prominent action per task.

### Library and import

```text
Learnora AI                                      Model available
Privacy checks pending. Use synthetic documents only.

Library                                        [Import document]
Open a document to read it or study its sources.

Document                               Type             Imported
[Lumen seminar.pdf]                    PDF          13 Dec, 14:10
[Orion notes.txt]                      TXT          13 Dec, 13:05
```

Use the name as the open button. Show newest first, format and local import date/time. Wrap long names and expose the full name to assistive technology. Names may repeat. Distinguish identical visible entries with a session-only ordinal, never a filesystem path. Preserve library scroll and return focus to the last opened item if still present.

```text
Import document                                            [Close]
One text-based PDF or UTF-8 TXT. No scanned-only PDFs.
Up to 5 MiB and 30,000 extracted characters.

[Choose file]   Lumen seminar.pdf
Learnora stores extracted text on this device.
Privacy checks pending. Use synthetic documents only.

                                          [Cancel]  [Import]
```

Use a native file chooser. Do not upload on selection. Show the basename and byte size, allow replacement and disable Import until one candidate passes basic checks. Preserve the exact byte boundary. Extracted length and readability are decided by the backend. Show a specific inline correction for rejected inputs, including unsupported scans, encrypted PDFs and invalid text. Clear the file handle when the dialog ends. Limits are provisional and must match the backend configuration.

### Study on a wide screen

```text
[Back to Library]  Lumen seminar.pdf            [Delete document]
Model available    Privacy checks pending · Synthetic use only

Reader                                  | [Summary]  [Ask]
[Previous]  Page 1 of 3  [Next]         | Key points
                                        | [Generate summary]
The Lumen seminar meets on Friday       | AI-selected extracts may be
in Cedar Hall.                          | inaccurate. Check each source.
                                        |
                                        | Partial coverage [Details]
                                        | Reviewed pages 1 and 3.
                                        | Page 2 has no readable text.
                                        |
                                        | “The Lumen seminar meets on
                                        | Friday in Cedar Hall.”
                                        | [View page 1]
```

Show normalized text, never execute embedded content or render a document as HTML. Use one continuous reader with page or paragraph headings. Previous and Next move between source units. Keep blank PDF pages in order with a readable warning. The toolbar follows the visible unit. Disable boundary actions at the first and last unit. Preserve reader position when switching tools. Delete stays visually separate from study actions.

**Summary.** Explain that the model selects original wording. Display one to five distinct verbatim extracts in source order, each with its own citation. Never fill missing points with generated text. Keep the accuracy warning visible for all results. The action starts only on request. Replace previous output when a new request starts.

### Ask and narrow-screen source return

```text
[Library]  Orion notes.txt          [Delete document]
[Reader]   [Summary]   [Ask]

Ask this document
[Who is the tutor?                         ]
[Ask document]

AI-selected evidence may be inaccurate.
Only selected passages reviewed. [Details]
“The tutor is Ben Park. He brings nine lenses.”
[View paragraph 2]
```

Use a labelled multiline question field and an explicit submit button. Enter inserts a newline. Ctrl+Enter submits when valid and idle. Reject whitespace locally. Explain context or byte limits using the server response. Keep the current question above its result and clear the result when the question changes. Show only checked excerpts, never an unverified model draft.

### Citation and coverage interaction

- Show the coverage message before the first result, including uncertain outcomes. For complete coverage say “All readable text reviewed” only when the returned ranges substantiate it and no pages were skipped. Never equate retrieval over an index with review of all text.
- When partial, show a persistent **Partial coverage** heading, actual reviewed ranges and any unreadable pages. A keyboard-operable Details disclosure lists reviewed and omitted spans separately. For partial units use a unit label plus one-based character positions relative to that unit. Do not mark an entire page reviewed when only a fragment was used. Missing or inconsistent coverage prevents a completeness claim.
- Label links “View page 3” or “View paragraph 2”. Include the result number in the accessible name for repeated labels. Verify document ID, version, readable unit, bounds and exact canonical excerpt before navigation. Convert absolute Unicode code-point offsets to browser text positions. Never use first-match search. If validation fails, withhold that point and explain the source cannot be verified. Withhold the result if no point remains.
- Save the initiating control and scroll position in memory. Focus the marked reader span with its source heading announced, leaving surrounding context visible. Use a tinted highlight, side rule and “Cited passage” label. On narrow screens activate Reader first. Provide “Return to point 2” or “Return to answer” to restore the tool, scroll position and focus. Do not put source text or offsets in the URL.

### Confirm deletion and recover

```text
Delete “Lumen seminar.pdf”?
This removes the local document, extracted text and linked
study data. Active work will stop. Your original file stays.
You cannot undo this action.

                              [Cancel]  [Delete from Learnora]
```

Focus Cancel first. Cancel, Escape and dismissal before confirmation send no request. After confirmation disable repeated submission. Once deletion is accepted, remove the document from view, clear linked results and show noncancellable cleanup progress. On success announce removal and focus the next library item or Import. If cleanup is interrupted, say “Removal is incomplete. Learnora will check cleanup at startup.” Refresh the library after recovery. Never infer successful deletion merely from an absent row.

## States and contract mapping

Paths omit the existing `/api/v1` prefix. Use the approved origin, bootstrap, bearer token, ETag and confirmation rules unchanged. The client holds secrets and private state in memory only. Treat text as untrusted. No content, filenames, secrets or questions in page URLs, browser persistence, diagnostics or analytics. Keep the browser title generic.

| Interaction and contract | Interface state and recovery | SRS |
| --- | --- | --- |
| POST /session then GET /readiness | Show “Checking local services…” until the session and storage are ready. For blocked storage, clear private views and show a safe corrective message with Check again. Allow only bootstrap and readiness while blocked. | NFR-01, NFR-02, NFR-03 |
| Limited readiness | If storage is ready but inference is unavailable, keep import, reading and deletion available. Explain disabled study actions with “Local model unavailable. Check Ollama and the installed model, then check again.” No download button or cloud fallback. | NFR-01, NFR-05 |
| GET /documents | Show loading text, then rows. Only a successful empty response shows “Your library is empty” and Import document. A failed list offers Retry without implying deletion. | FR-01 |
| POST /documents | Show sent bytes separately from server validation. After 202 show processing stages. On commit read the new document. On failure explain the reason and return to file selection. | FR-01, FR-02, NFR-02 |
| GET /documents/{id} | Load text and units with the returned ETag. Show page warnings and disable stale controls while loading. Clear unavailable selections and refresh the library. | FR-03, NFR-04 |
| POST /documents/{id}/summaries | Send If-Match. Start with “Generate a summary to see cited extracts.” Show progress, then coverage, points and source controls. | FR-04, NFR-06 |
| POST /documents/{id}/questions | Send If-Match and question in the body. Show current-task progress, then cited evidence or an explicit uncertainty message. | FR-05, FR-06, NFR-06 |
| GET /operations/{opId} | Poll about once per second. For queued or running, show stage and stage-local counts when known, otherwise indeterminate progress. A 200 response can contain a failed job. Publish only successful, current results. | NFR-05 |
| POST /operations/{opId}/cancel | Offer Cancel only when cancellable. Show “Stopping…” until confirmed. Discard incomplete work. On 409 check status for a commit that already finished. Never assume cancellation from a closed dialog. | NFR-05 |
| DELETE /documents/{id} | Use the reader ETag and confirmation header only after explicit confirmation. Track the accepted delete operation through completion or recovery. | FR-07, NFR-02 |

**Privacy wording.** Display “Model available” only when inference is ready. Show “Checking” or “Status unavailable” if readiness is stale. Retain “Privacy checks pending. Use synthetic documents only.” while acceptance is open. Readiness does not certify network isolation, storage permissions or complete deletion. Do not use a lock badge, green shield or “Fully private” claim.

**Uncertainty.** For missing evidence say “I couldn't establish this from the passages reviewed.” For conflict say “The reviewed passages disagree. I can't give a definitive answer.” Distinguish ambiguity and incomplete coverage. Keep the question or task visible, expose coverage and offer Return to reader. An uncertain result is a completed study request. A failed model call gets an error and manual retry instead.

**Long operations and errors.** Keep an operation strip accessible when navigating away. Allow only one heavy task. Disable conflicting actions with a visible explanation. After the provisional 10-second threshold show “Still working” without inventing an ETA. Use actual server outcomes for timeout, memory and disk failures. Preserve safe committed data. Announce safe error text, correction and optional request ID. Never show stack traces or raw model output.

- On expired session clear private UI state and bootstrap again. On forbidden origin stop and advise reopening the trusted local app. On a stale version, missing reader or missing precondition, refresh before another action.
- For a busy response point to active work if known. If polling disconnects, resume status checks when possible. For an expired job or lost mutation response refresh the library and explain what remains unknown. Never automatically repeat import, deletion or generation.
- Check launch ID, operation ID, selected document, version and local selection generation before applying study responses. Invalidate on switch, including switch away and back. Cancel superseded work when allowed. A background completion must not steal focus or reopen an old document. On loss of storage safety clear content immediately.

## Local design system

Use native controls and lightweight CSS. Use installed Segoe UI with system-ui and sans-serif fallbacks. Bundle any required icons as local, original inline SVG with text labels. Decorative SVG is hidden from assistive technology. No web fonts, CDN, remote imagery, paid assets, analytics or network-dependent components.

| Token | Specification |
| --- | --- |
| Type | Base 16 px at default zoom, expressed in rem. Body line height 1.5, reader 18 px at 1.65 and about 65 characters per line. Headings 28/22/18 px semibold. Metadata 14 px minimum at default zoom. |
| Surfaces | Canvas #F5F7FA, reader and cards #FFFFFF. Main ink #18283B and secondary ink #48596C. |
| Actions | Primary #00665E with white label, hover #004E48. Secondary white with #65758A border and dark text. Destructive #A52336 with white label only at confirmation. Underlined links and focus ring #214EC4. |
| Notices | Warning or marked passage #FFF3D5 with #923814 text. Pair every status with words and a shape or icon. Avoid color-only distinctions. |
| Spacing | 4 px base with 8, 12, 16, 24 and 32 px steps. Cards have 16–24 px padding, 12 px corners and subtle dividers. Use rows for repeated documents and one surface for related extracts. |
| Controls | At least 44 × 44 CSS px targets, 8 px separation, visible labels, 8 px corners. Use a 3 px focus ring with a 2 px white gap. Keep disabled explanations visible. |

Calculated contrast using relative luminance: main and secondary text on white 14.94:1 and 7.19:1, white on primary 6.86:1, white on destructive 7.26:1, link on white 7.11:1, warning text on tint 6.80:1. Control border against white is 4.70:1. These are design values. Verify rendered states, forced colors and zoom separately.

## Responsive behavior and keyboard access

- **1,024 CSS px and wider:** centered shell up to 1,440 px, 24 px gutters, roughly 60% reader and 40% study panel. Keep both panes independently navigable with labelled regions. Ensure focused content clears sticky headers.
- **Below 1,024 px:** use one scroll surface with Reader, Summary and Ask tabs. Keep task state and reading position in memory across tabs. Below 640 px use 16 px gutters, stacked library metadata, wrapping status labels and full-width primary actions. Dialogs may fill the viewport with a visible title and reachable actions.
- At 320 CSS px and enlarged text, wrap excerpts and long filenames. Avoid horizontal page scrolling, fixed-height text boxes and clipped controls. Respect reduced motion and Windows high-contrast settings.
- Provide a skip link, semantic headings, labelled regions, native buttons and ordered extracts. Tab follows visual order. Arrow keys, Home and End move within a tab list. Enter or Space activates a tab without triggering AI. Focus stays in modal dialogs until dismissed and returns to the trigger where available.
- Announce stage changes, completion, uncertainty and cancellation through a polite live region. Do not announce every poll. Use an alert for blocking failures. Associate field errors with inputs and focus the first invalid field. Avoid automatic focus changes on background updates.

## Component hierarchy

```text
AppShell
  SkipLink · Header · ReadinessNotice · OperationStrip · LiveStatus
  Library
    DocumentList → DocumentRow
    ImportDialog → FileChooser · FieldError
  StudyWorkspace
    DocumentHeader → BackButton · DeleteDialog
    Reader → UnitNavigator · SourceUnit · MarkedExcerpt · ReturnControl
    ToolTabs → SummaryPanel | AskPanel → QuestionField
    StudyResult → AccuracyNotice · CoverageDetails · ExtractList | Uncertainty
    ExtractList → ExtractPoint → CitationButton
  Shared → ActionButton · StatusNotice · Progress · ConfirmationDialog
```

## Review decisions and verification

1. **Upload cancellation gap.** No operation ID exists before 202. Allow dismissal before submission and show upload progress during transfer. Do not promise server cancellation until the contract supplies a cancellable operation. If guaranteed cancellation during transfer is required, seek a contract decision first.
2. **Deletion recovery gap.** The library excludes deleting records and operation IDs expire. After restart the UI can show general recovery status only. Confirm that this is sufficient for V1. A per-document recovery history would need a separate decision.
3. **Privacy and limits.** Readiness offers no independent privacy attestation or dynamic limit fields. Approve the pending-verification wording and keeping displayed provisional limits aligned with the backend release. No contract changes proposed for this phase.

Before UI acceptance, walk the flows with synthetic documents, keyboard only, screen reader, 200% text sizing, narrow reflow and forced colors. Test duplicate names, Unicode spans, incomplete coverage, stale operations, rejected inputs, interrupted deletion and missing inference. Use the [existing requirement mapping](api-design.md#requirement-to-design-traceability) for V1 checks and future FR-08 through FR-12. No usability, accessibility, production AI or privacy pass is claimed.
