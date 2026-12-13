# Learnora AI — System architecture

Phase 4A · Proposed design for one student on one Windows account

The [SRS](requirements.md) governs all releases and acceptance checks. [Technical decisions](technical-decisions.md) set the development configuration. Phase 3D established readiness to design with synthetic data only. This document specifies intended behavior. Database schema, API contracts and implementation await separate approval.

**Decision requested for FR-04.** Use extractive summaries in V1. Each key point quotes a short, complete passage with its source. Free-form summaries would restate or combine claims in new wording. The [PoC](ai-reliability-results.md) supports testing the extractive approach only. Confirm that presentation before narrowing the product scope. Retain the existing fact coverage, grounding and partial-coverage checks.

## Components and trust boundaries

Use one React client, one FastAPI application running under Uvicorn, an embedded SQLite database and a local Ollama process. Keep all software and AI usage free of charge. No paid API, subscription, credit, remote inference, analytics, CDN, model pull or runtime package download. Use bundled assets and the installed Gemma 3 1B model.

```mermaid
flowchart LR
    U[Student] --> UI[React in local browser]
    subgraph App[FastAPI process]
        Gate[Origin and session checks]
        Work[Study coordinator]
        Docs[Import and source reader]
        Evidence[Retrieval and validation]
        Store[Private storage guard]
        Gate --> Work
        Work --> Docs
        Work --> Evidence
        Docs --> Store
        Evidence --> Store
    end
    UI <-->|Same origin on loopback| Gate
    Evidence <-->|Local inference adapter| AI[Ollama and Gemma 3 1B]
    Store --> DB[(SQLite)]
    Store --> Temp[Private staging area]
```

- React owns selection, progress, cancel and retry actions, deletion confirmation, warnings and accessible source views. Keep private UI state in memory and clear stale results when switching documents. Display citations as local navigation controls. Label AI-assisted material as potentially inaccurate.
- FastAPI is the sole entry point for UI operations. Check the expected host and exact local origin, reject unrelated browser origins and require a per-launch session secret for private operations. Never place secrets or private text in URLs. Disable persistent caching of private responses, external resources and unrestricted cross-origin access. Render source and model content as escaped text.
- The coordinator tracks one heavy study operation at a time in memory. Keep progress, cancellation and reading previously committed text responsive. Use a bounded local worker for blocking extraction so excessive parser time or memory can be contained. No external queue or separate retrieval service.
- Only the storage layer opens SQLite or managed files. Use short transactions and parameterized operations. Do not hold a write transaction while waiting for inference. SQLite has no network listener.
- Only the backend inference adapter contacts the fixed loopback Ollama address. Disable proxy use, redirects and cloud features. The model receives bounded evidence as untrusted data, never application credentials, filesystem access or tools. A local browser origin check cannot isolate other native processes on the same account. Treat that account and the local model service as trusted prerequisites.

## Import and evidence flow

```mermaid
flowchart TD
    Pick[Local PDF or TXT] --> Guard{Storage verified?}
    Guard -->|No| Stop[Block operation and explain recovery]
    Guard -->|Yes| Validate[Bound bytes and validate content]
    Validate --> Extract[Extract by PDF page or TXT paragraph]
    Extract --> Check{Readable and within limits?}
    Validate -->|Invalid| Reject[Discard staging and report reason]
    Check -->|No| Reject
    Check -->|Yes| Split[Chunk and retain original source spans]
    Split --> Commit[Commit document and source map together]
    Commit --> Rank[Rank passages for selected document]
    Rank --> Budget[Build bounded evidence windows]
    Budget --> Select[Local structured selection]
    Select --> Verify{Source and support verified?}
    Verify -->|Yes| Show[Show cited text and reviewed ranges]
    Verify -->|No| Abstain[Withhold unsupported claims and explain gaps]
```

1. Validate the runtime location before accepting an upload body or allowing any framework spooling. Stream with a byte counter independent of declared length. Treat the filename as display data. Reject traversal, mismatched content, binary text, invalid UTF-8, corrupt or encrypted PDFs and other unsupported formats. Apply the provisional 5 MiB byte limit before expensive parsing.
2. Use pypdf for text-bearing PDFs. Preserve physical page numbers, warn about unreadable pages and exclude those pages without renumbering. Reject documents with no readable text. No OCR. For TXT normalize line endings and number nonempty paragraphs separated by blank lines. Enforce the provisional 30,000 normalized Unicode code point limit before adding labels or overlap. Bound decompression and worker resources separately from file size.
3. Preserve canonical extracted text. Split at paragraph and sentence boundaries within each source unit. Split oversized sentences into smaller spans with enough surrounding context to preserve qualifiers or withhold them. Track document identity, source version, page or paragraph and character offsets. Keep normalized search terms separate from display text. Deduplicate overlapping spans by source position.
4. Commit only complete, valid imports. Reopen from stored text and source locations. Prefer no permanent original-byte copy. Leave the user's selected file untouched. Derive the search index locally from committed text and discard it on deletion. Recheck that a document still exists and matches the active version before publishing a result.

## Study interaction and long documents

```mermaid
sequenceDiagram
    actor Student
    participant UI as React
    participant App as FastAPI
    participant S as Source store
    participant M as Local Ollama
    Student->>UI: Ask a question or request key points
    UI->>App: Selected document and task
    App->>App: Validate session, selection and nonblank question
    App->>S: Read only the selected document version
    S-->>App: Source spans and readable ranges
    loop Each bounded window while active
        App-->>UI: Progress and reviewed ranges
        App->>M: Untrusted passages and selection instructions
        alt Cancelled or timed out
            App->>M: Close active request
            App-->>UI: Stop and discard incomplete result
        else Selection returned
            M-->>App: Candidate IDs or uncertainty
            App->>App: Check structure, relevance, conflicts and support
        end
    end
    opt Operation completed and selection unchanged
        App->>S: Resolve exact cited spans again
        alt Supported evidence
            App-->>UI: Cited extracts, coverage and AI warning
        else Insufficient evidence
            App-->>UI: Explain what cannot be established
        end
    end
```

**Budget.** Use a 4,096-token context and at most 512 output tokens. Before each call, subtract the output reserve, rendered template, instructions, schema overhead, question, labels and safety margin. At most 3,584 tokens remain for all input combined. Validate the token-count method against the installed model before relying on it. Shrink or split evidence if necessary. Reject an oversized question with guidance rather than silently truncating it. Never equate characters with tokens or accept a response after unexpected truncation.

**Questions.** Search all readable chunks of the selected document with lightweight local term matching. Score overlap, preserve relevant adjacent context and check competing passages across the document. Start with up to five candidates per window as in the PoC. Check other plausible matches before making a definitive claim. If omitted material could resolve a conflict, abstain. Distinguish “not found in the reviewed passages” from absence throughout the document.

**Summaries.** Walk readable sections in order, including the middle. Select candidates in bounded windows, merge duplicates, check contradictions across windows and choose up to five distinct supported points. Track processed, omitted and unreadable source ranges separately. Report the actual ranges when coverage is partial. A cancelled or failed run cannot be passed off as an intentionally partial summary. Multi-window quality, coverage and latency remain unverified.

**Validation.** Require a constrained list of candidate IDs or explicit uncertainty. Reject malformed, incomplete, unknown or cross-document references. Resolve each ID against its request and source version. Independently check subject, relation, dates, numbers, units, negation and qualifications against the complete supporting passage. A valid location proves where the text came from, not that it answers the question. A unique direct match may replace an irrelevant selection only if it passes the same checks. Never expose raw model prose. Withhold disputed or unsupported points. When none survive, identify the missing or conflicting evidence. The PoC's English patterns cannot guarantee these checks for arbitrary documents.

## Private storage, cancellation and recovery

All managed private disk writes, including upload spools, extraction scratch space, indexes, SQLite temporary files, journals and sidecars, belong under `%LOCALAPPDATA%\LearnoraAI`. Prefer memory for transient content. Check the resolved root and descendants for local fixed storage, workspace separation, sync overlap, junctions, redirection and unintended access before writes. Block persistence when checks are inconclusive. Never fall back to system temp or the repository. Use opaque internal identifiers. Keep content, filenames, prompts, answers, secrets and paths out of diagnostics, browser persistence and error details. Verify logging behavior of dependencies and Ollama separately.

```mermaid
sequenceDiagram
    actor Student
    participant UI as React
    participant App as Coordinator
    participant Store as Private storage
    Student->>UI: Request deletion
    alt Cancel
        UI-->>Student: Leave document unchanged
    else Confirm
        UI->>App: Delete selected document
        App->>App: Block new work and invalidate outstanding results
        App->>Store: Record pending deletion and hide document
        App->>Store: Remove managed files and linked data
        alt Cleanup complete
            Store-->>App: Commit final removal
            App-->>UI: Clear state and refresh study totals
        else Failure or interruption
            App-->>UI: Report incomplete cleanup if still connected
            Note over App,Store: Resume pending cleanup after validated restart
        end
    end
```

- On cancellation stop scheduling work, signal the worker, close the inference request and ignore late results. Invalidate stale operation identifiers. Verify termination before reusing a worker. Roll back incomplete writes and release temporary files on success, rejection, failure and cancellation.
- On parser error, out-of-memory, unavailable storage or inference failure, retain previous committed records. Return a safe reason and corrective action. If Ollama or the model is absent, disable AI operations and retain local reading when storage is safe. No automatic retry, cloud fallback or model download.
- Start with the [provisional timing policy](technical-decisions.md): progress immediately, slow notice after 10 seconds, 30 seconds of inactivity for loaded inference and a 240-second ceiling per request including cold startup. Use elapsed time for the hard deadline. Show multi-window progress and allow cancellation throughout. Extraction and whole-operation limits still require measurement.
- On startup verify storage before SQLite recovery. Preserve live journal files, resume interrupted deletions and remove only known abandoned staging items before accepting work. If cleanup fails, report it and keep affected data inaccessible. Delete managed copies, text, indexes and linked learning records including attempts. Refresh derived totals. Never remove the user's original. Logical deletion does not guarantee forensic erasure.

## Windows startup

**Development.** Use the existing isolated Python environment, local Ollama with `OLLAMA_NO_CLOUD=1` and `OLLAMA_HOST=127.0.0.1:11434`, and Vite bound to loopback. Once the frontend exists, use a fixed local Vite proxy to FastAPI so the browser sees one origin. Validate the development origin explicitly and limit workspace file access. Use synthetic documents only.

**Planned one-click launch.** A Windows shortcut starts a local launcher under the signed-in user. Detect a verified running instance or refuse conflicting ports. Check storage and bundled assets. Reuse a verified local-only Ollama service or start the installed executable with the approved environment. Verify its identity, binding and model digest before enabling inference. If configuration cannot be verified, keep inference disabled. Start one Uvicorn instance on loopback to serve the built React assets and backend together. Wait for readiness before opening the default browser. No runtime Vite server, installer or administrator rights expected. On explicit exit cancel work, close storage and stop only processes owned by this launch. Browser tab closure alone is not a reliable shutdown signal.

## Proposed module placement

Paths describe responsibilities only. No scaffolding is part of Phase 4A.

| Location | Responsibility |
| --- | --- |
| frontend/src/ | React document library, reader, study views, status and local client. Add practice, dashboard and assignment views in their releases. |
| backend/app/ | Application startup, session checks and operation coordination. Group import and source mapping in documents/, retrieval and validation in study/, Ollama access in inference/ and runtime checks and SQLite operations in storage/. |
| backend/prompts/ | Versioned selection instructions without user data. |
| backend/tests/ and backend/tests/fixtures/ | Component and integration checks with synthetic documents. |
| scripts/ and scripts/benchmarks/ | Windows startup tooling and isolated evaluation respectively. Keep experimental rules separate from production code. |
| docs/ | Requirements, decisions, design and test evidence. |

V2 adds local quiz, scoring, revision and dashboard logic to the same application. V3 adds manual assignment management. Neither requires a separate service. OCR and reminders remain outside approved scope.

## Requirement ownership and planned verification

Each row is a design-level test link. Use the [SRS test convention](requirements.md#verification-and-traceability) for individual cases and retain all original acceptance conditions. These checks are planned, not recorded passes.

| Requirement | Owner | Verification focus |
| --- | --- | --- |
| FR-01 | Library and document store | Import both formats, restart, reopen and compare selected text. |
| FR-02 | Import guard and parser | Exercise every invalid class and both independent boundaries, including rejected-file cleanup. |
| FR-03 | Source mapper and reader | Check mixed and blank pages, TXT paragraph breaks, warnings and exact numbering. |
| FR-04 | Summary selector and reader | Check cited point count, fact coverage and forced partial coverage including middle passages. |
| FR-05 | Question coordinator and citation viewer | Switch between contradictory documents, open exact excerpts and reject blank questions before inference. |
| FR-06 | Evidence validator | Challenge absent, ambiguous and conflicting facts, foreign IDs and valid IDs with wrong claims. |
| FR-07 | Deletion coordinator and storage | Cancel, confirm, interrupt and restart. Check linked data, totals and original file integrity. |
| FR-08 | V2 quiz and evidence modules | Verify up to five cited items, three distinct choices, one supported key, grading, explanations and insufficient evidence. |
| FR-09 | V2 scoring module | Check unrounded cumulative results by topic and document, duplicate submissions and the below-60% boundary after five graded answers. |
| FR-10 | V2 revision module | Order weak topics by ascending accuracy, open missed passages and offer practice without qualifying history. |
| FR-11 | V2 dashboard | Reconcile attempt counts, correct and total answers and weak topics after restart and deletion. |
| FR-12 | V3 assignment module | Validate title and local dates, edit, complete, restart, delete and check overdue transitions. |
| NFR-01 | Launcher, browser, API and inference adapter | Monitor IPv4 and IPv6 listeners, outbound attempts and DNS under scoped isolation, including startup and missing model. |
| NFR-02 | Storage guard and recovery | Trace all writes including spooling and sidecars. Simulate synced, redirected and shared roots, cancellation and crash recovery. |
| NFR-03 | Session guard, UI and diagnostics | Test unrelated origins, traversal and synthetic markers in URLs, caches, logs, storage and errors. |
| NFR-04 | Reader and inference adapter | Inject instructions, markup and links. Verify no execution, external requests or unauthorized access. |
| NFR-05 | Coordinator and workers | Force budget exhaustion, cancellation, timeout, missing model, parsing, memory and disk failures. Verify progress and intact records. |
| NFR-06 | Study views and benchmark harness | Inspect warnings and sources. Repeat the frozen rubric twice, independently review support and record failures, latency and resource use. |

**Open gates.** Production grounding, paraphrases, full-length coverage, independent human review, privacy under scoped isolation, real storage behavior and end-to-end timeouts remain pending. The [baseline](benchmark-results.md) and [setup record](environment-setup.md) establish component observations only. The next design stage requires approval before defining database and API details.
