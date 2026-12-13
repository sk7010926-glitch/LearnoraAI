# Learnora AI — A Privacy-Preserving Offline AI Learning and Document Analysis System

Software Requirements Specification · Approved in Phase 2 · FR-04 clarified in Phase 4B

## Objectives and users

Help students understand and study private academic documents without transmitting their data externally. Students should be able to check AI claims against the original text, identify gaps in their understanding and plan revision and coursework.

The primary user is a student working under one Windows account on a personal computer. Typical use cases include summarizing lecture notes, checking a definition against a textbook chapter, practising missed topics and tracking assignment deadlines. Shared accounts, instructor grading and multi-user collaboration are outside scope.

## Releases and operating assumptions

| Release | Scope |
| --- | --- |
| V1 | Import and read one selected document at a time, summarize it, ask grounded questions and manage local data privately. |
| V2 | Add practice quizzes, weak-topic analysis, personalized revision and a learning dashboard. |
| V3 | Add manual assignment tracking. Optional candidates include scanned PDF support through local OCR and local reminders. These require separate approval and have no release acceptance criteria yet. |

Each release retains earlier requirements. The baseline is React with Vite, FastAPI, SQLite and local Ollama running Gemma 3 1B. Offline use assumes the software and model are already present. V1 evaluation uses English material. Other languages are unvalidated.

The provisional trial limits are 5 MiB per file (5,242,880 bytes) and 30,000 extracted characters per document. Phase 3 feasibility testing must confirm or revise both. CPU speed, available RAM and model context constrain response time and coverage. No dedicated GPU or fixed response time is assumed.

## Verification and traceability

Give each test a stable ID such as TC-FR-02-01 or TC-NFR-01-01 using its primary requirement and a sequence number. Record all covered requirement IDs, release, fixture version, preconditions, steps and expected result. For each run record the build, configuration, actual result, status (pass, fail, blocked or not run) and evidence or defect reference. Maintain links in both directions. Before release, check that every applicable row and acceptance condition maps to a test and every test maps to an existing requirement. A written check alone is not a pass.

Use controlled responses to verify application behavior independently of model quality. Apply the separate live-model checks below to FR-04 through FR-06, FR-08 from V2 and NFR-06.

## Functional requirements

Each row specifies required behavior and a release acceptance check. Use synthetic fixtures only.

### V1 — Private document study

| ID | Requirement | Acceptance check |
| --- | --- | --- |
| FR-01 | Let the student select a local text-based PDF or UTF-8 TXT file, import it through the local backend and reopen it from a document list. | Import one of each, restart and open each by name. The displayed text matches the selected file. |
| FR-02 | Validate type, content, size and extracted length in the backend. Reject mismatched formats, invalid UTF-8 TXT, empty or whitespace-only text, corrupt or encrypted PDFs and PDFs without extractable text. | Reject one fixture per invalid class plus a DOCX, a renamed binary and an image-only scan. Test each configured limit independently, accepting exactly the limit and rejecting one unit over. Retain no rejected file or record after cleanup. |
| FR-03 | Preserve PDF page numbers and numbered TXT paragraphs for source lookup. Treat blank lines as TXT paragraph breaks. Flag PDF pages without readable text and exclude them from analysis. | A three-page PDF with a blank middle page shows a warning and retains page 3. A two-paragraph TXT links the second passage to paragraph 2. |
| FR-04 | Generate up to five extractive key points from the selected text. In V1, quote source passages verbatim and cite each point. Disclose partial coverage when only part of the text was processed. | On a short fixture with three distinct facts, show 1–5 cited points. Force a context limit and verify that the result identifies the covered range as partial. |
| FR-05 | Answer a nonblank question using only passages from the selected document. Show a page or paragraph reference and a viewable supporting excerpt for each factual claim. | Import two files with conflicting dates. Switch between them and ask the same question. Each answer uses the selected date and opens the correct excerpt. A blank question makes no model request. |
| FR-06 | When evidence is missing, ambiguous or conflicting, explicitly state what cannot be established from the reviewed text. Never substitute a guess. Suppress answers or summary points with missing or unresolvable references. If none remain, report insufficient evidence. | Test absent, ambiguous and contradictory evidence. Each response states uncertainty without a definitive answer. Inject a nonexistent citation and a citation from another document. Verify both claims are withheld and an empty result explains why. |
| FR-07 | Let the student confirm or cancel deletion of a document and its managed copies, extracted text, indexes and linked study data. Leave the user's original file untouched. | Cancel preserves the record. Confirm and restart. No linked records or managed files remain, dashboard totals exclude deleted attempts from V2 onward and the original is unchanged. |

For FR-02, measure original file bytes and Unicode code points in extracted text after converting CRLF and CR to LF, before chunking or adding labels. Use a valid PDF with little text for the byte boundary and ASCII TXT for the character boundary. Passing both limits does not imply that all text fits the model context. For FR-05, disclose when only selected passages were reviewed and limit absence claims to those passages.

### V2 — Guided practice

| ID | Requirement | Acceptance check |
| --- | --- | --- |
| FR-08 | Generate up to five cited multiple-choice questions for a selected document and student-entered topic. Each has three distinct options and one keyed answer. Show the score and cited explanations after submission. Report insufficient evidence if no valid item can be produced. | Generate a quiz on a supported topic and inspect each key against its excerpt. Submit two correct responses out of three controlled items and verify 2/3. An unrelated topic yields no quiz. |
| FR-09 | Group submitted answers by document and topic. Use cumulative correct answers divided by graded answers, without rounding. Count each submitted attempt once. Mark a topic weak below 60% correct after at least five graded answers. Show insufficient history before then. | Verify that 2/4 is insufficient, 2/5 is weak and 3/5 is not weak. Resubmitting the same attempt leaves counts unchanged. A second document with the same topic keeps separate counts. |
| FR-10 | Recommend revision for weak topics in ascending accuracy order, linking to passages from missed questions. Offer practice when no weak topic qualifies. | With scores of 2/5 and 1/5, list 1/5 first. Open its missed passage. An empty history offers practice. |
| FR-11 | Show completed quiz count, correct and total answers, and weak topics by document on a local dashboard. | Submit two quizzes scoring 2/3 and 1/2. After restart show two attempts and 3/5 for that document. An unused document shows no attempts. |

### V3 — Assignment tracking

| ID | Requirement | Acceptance check |
| --- | --- | --- |
| FR-12 | Create, edit, complete and delete local assignments with a nonblank title and valid local due date. Flag unfinished work due before today as overdue. | Reject blank titles and impossible dates. Move a due date from today to yesterday and verify the overdue flag. Complete and restart to verify persistence and flag removal. Delete and verify absence. |

## Non-functional requirements

These apply from V1 to all delivered features. Repeat applicable checks for each release.

| ID | Requirement | Acceptance check |
| --- | --- | --- |
| NFR-01 | Keep UI assets, API traffic and inference local. Bind application services to loopback and use only local Ollama. Disable telemetry, external resources, automatic downloads and cloud fallback. | Run delivered workflows with external networking disabled and the model present. Inspect listeners and application traffic for zero non-loopback listeners or outbound external requests, including during model failure. |
| NFR-02 | Store all application-managed private files, temporary content, extracted text, indexes, SQLite databases and sidecars, study history and assignments under %LOCALAPPDATA%\LearnoraAI outside the workspace. Before writing, verify a local, unsynced location restricted to the intended user. Fail closed if verification fails. | Inspect file writes during import, study and restart. Simulate a synced or broadly accessible directory. Both cases block persistence with an actionable warning and no fallback writes. |
| NFR-03 | Keep document content, filenames, prompts and answers out of logs, URLs, persistent browser storage and error details. Use opaque identifiers and reject paths that escape managed storage. Restrict browser API access to the local application origin. | Use unique marker strings and inspect logs, URLs, browser storage and errors for zero matches. Reject a traversal filename and a request from an unrelated browser origin without reading or changing private data. |
| NFR-04 | Treat document text as untrusted evidence. Never execute embedded instructions, scripts or links. Give model output no authority to run commands, access files or initiate network requests. | Import text asking the app to fetch a URL and render script markup. Verify no fetch, script execution or file access beyond the selected study operation. |
| NFR-05 | Show progress during extraction and inference. Bound model input to the configured context including prompt and output allowance. On parsing failure, timeout, unavailable model, insufficient memory or storage failure, stop the affected operation, explain recovery and preserve prior valid records. | Force each failure. Verify progress clears, a retry or corrective action appears and no incomplete result is saved. With Ollama stopped, previously imported text remains readable. Check a long input against the configured budget. |
| NFR-06 | Label generated study material as AI-generated and potentially inaccurate. Make supporting text accessible for review. Evaluate grounding on a fixed synthetic set before release. | Verify the warning and source access. Apply the quality checks below and record model, context setting, PC specifications, response times and scores without private content. |

### Privacy verification details

- **NFR-01** covers the UI, API and local inference service. Verify IPv4 and IPv6 bindings where enabled. Monitor attempted connections and external DNS lookups attributable to each component, including startup and missing-model paths. Even blocked external attempts fail the check. Use a clean browser profile to separate unrelated traffic.
- **NFR-02** applies before the first disk write, including framework upload spooling, extraction scratch files and database temporary files. Use memory or the verified private root. Resolve redirected paths and junctions before use. Reject unknown, remote, synced or shared locations. Never fall back to system temp or the workspace.
- **NFR-02 and FR-07** require removal of transient files on completion, rejection, cancellation or failure. After an interrupted run, remove abandoned temporary files on the next startup after validating the root and before accepting new work. Test each path with synthetic markers. Preserve active database recovery files and valid records. Report cleanup failures without exposing private paths. Deletion means logical removal, with no forensic erasure guarantee.
- **NFR-03** also covers study records, application and inference logs, browser caches and persisted browser databases. Verify private responses prohibit caching and no synthetic markers persist there after restart. The original file stays at the user's chosen location.

## Quality checks and limits

Use the same two versioned synthetic English documents, one PDF and one TXT, with fixed questions, expected passages and a human-prepared answer key. Freeze the fixture hashes, prompt templates, case order and scoring rubric before each evaluation. Record the app build, Ollama version, exact Gemma model tag and digest, quantization, context size, output budget, sampling settings, seed when supported, text selection settings and hardware. Reset conversation state between cases. Run the full suite twice under the same configuration and report each run separately, including errors and variation. Apply the proposed thresholds to each run without choosing the better result.

Score two dimensions separately for answers, summary points and quiz keys. Report counts and denominators for both.

1. **Citation validity** requires the reference to resolve to the selected document and the shown excerpt to match the cited page or paragraph. Count missing references on factual claims as invalid. Require every displayed factual claim to have a valid citation.
2. **Factual grounding** requires a human reviewer to confirm that the cited text supports the complete claim, including qualifiers, against the answer key. A real excerpt about a different date can pass citation validation and fail grounding. Count unverifiable claims as unsupported. Include this mismatch as a negative control for scoring. Score pure abstentions separately from factual claims.

- For ten answerable questions, require at least eight correct answers fully supported by their cited excerpts. Count abstentions as misses. For five unsupported questions, require five explicit uncertainty responses without invented facts.
- For each document, identify three key facts in advance. Require at least two of those facts in its summary and verify every displayed point against its cited source.
- From V2, review five generated questions across supported topics. Require five resolvable citations and at least four unambiguous, source-supported keys. Report fewer than five generated items as an incomplete evaluation.

These are proposed sample acceptance thresholds. Gemma 3 1B can miss relevant passages, misinterpret wording or produce plausible errors even with valid references. Students should verify important claims. Topic scores describe practice history and cannot establish mastery.

V1 and V2 exclude OCR, image interpretation, handwriting, password-protected files, office documents and audio or video. Mixed PDFs use only extractable text. Reading order, complex tables, formulas and diagrams may be lost. The system cannot recover omitted evidence or guarantee complete coverage of long documents.

## Phase 3 feasibility testing

For FR-02, FR-04, FR-05, NFR-05 and NFR-06, benchmark extraction, summarization and Q&A on short, typical and near-boundary synthetic inputs. Record actual file sizes and text lengths. Use the evaluation configuration record above plus Windows version, CPU, installed RAM, GPU and VRAM if present, acceleration mode and resource sampling interval.

For each configuration and workload, measure one cold run with the model unloaded and at least three warm runs with it loaded for inference. For extraction, distinguish first and repeated processing. Record elapsed time from operation start to usable result or failure, CPU utilization, peak RAM, GPU utilization and peak VRAM where available. Include the local model service in resource measurements. Distinguish absent hardware from unavailable counters. Report individual results, warm medians, timeouts, memory failures and any partial coverage.

Use measured results and grounding scores to recommend demonstration hardware, model context and output budgets, import limits, response-time targets and timeouts for approval. No performance threshold is established by this specification.
