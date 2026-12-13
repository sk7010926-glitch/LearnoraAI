# Phase 3D — Technical feasibility decisions

13 December 2026 · Ready for system design review · AI quality and privacy acceptance pending

## V1 development configuration

Retain React and Vite, FastAPI, SQLite and local Ollama with Gemma 3 1B Q4_K_M. Use the [assessed Windows PC](feasibility-study.md), [verified environment and model digest](environment-setup.md) and [Python pins](../backend/requirements.txt). Keep software and AI use free of charge under the [project rules](project-rules.md). No cloud inference, paid services or automatic model downloads.

Use 4,096 context tokens, including instructions and output, with at most 512 generated tokens. Reserve the output allowance before fitting passages and account for prompt formatting. Start with one request at a time, GPU auto-selection and temperature zero. The [baseline comparison](benchmark-results.md) found no quality gain at 8,192 on the fixed set. Larger coverage remains a separate design problem.

## Evidence and SRS compatibility

The [synthetic PoC](ai-reliability-results.md) supports the following design direction. Its narrow English rules have not established general factual reliability.

1. Keep page or paragraph locations and document identity with extracted passages. Search only the selected document. Rank by local term overlap and fit a small candidate set into the context. The PoC used up to five passages. Treat this as a starting point.
2. Ask the model for a structured selection of evidence IDs or uncertainty. Resolve IDs against the selected source and verify the excerpt. Check the subject, requested relation, qualifiers and competing passages independently. Reject unsupported claims even when an ID exists.
3. Show exact cited passages. When the model chooses an irrelevant passage, an independent check may recover a unique direct match. Withhold uncertain or conflicting material. Explain which fact cannot be established and identify any partial coverage. Never substitute a guess or silently imply the entire document was reviewed.
4. For summaries, select distinct supported key passages, up to five under FR-04. An extractive summary quotes source wording. Free-form generation rewrites or combines ideas and can introduce claims. The successful PoC demonstrated selection of up to three passages, without validating free-form synthesis.

| [SRS](requirements.md) area | Decision and remaining evidence |
| --- | --- |
| FR-01–03, FR-07 | Retain PDF/TXT scope. Parser probes do not establish import, rejection, persistence, source navigation, cleanup or deletion behavior. |
| FR-04 | Cited extractive key points fit the stated 1–5 point check. Confirm extractive-only presentation for V1 before treating it as a product limitation. Free-form summaries have no demonstrated acceptance. |
| FR-05–06 | The cited excerpt approach fits direct questions. Test document switching, conflicting sources, paraphrases and specific uncertainty messages. A generic UNKNOWN response alone does not explain every failure. |
| NFR-01–04 | Keep all privacy and security checks. The directory and listener observations below cover only part of these requirements. |
| NFR-05–06 | Recovery, full workflow latency, user-visible warnings and independent grounding review remain open. Keep all existing thresholds. |

No SRS change was made. Limiting supported questions to the PoC's patterns, removing long-document coverage disclosures or reducing the accepted input limits would require explicit approval. V2 and V3 remain unchanged.

## Provisional operating policy

- **Import limits.** Retain 5 MiB per file and 30,000 normalized extracted characters independently for development. The byte boundary used low-text PDFs and the length probes used simple synthetic text. A 30,000-character import does not guarantee whole-document inference. The 4,096 trial used only 9,000 characters from the ends. Test middle-only facts, dense pages, cross-page conflicts, varied token density and decompression memory before finalizing.
- **Timeouts.** For development, show progress immediately and flag a slow response after 10 seconds. Try a 30-second inactivity limit for already-loaded inference and a 240-second total ceiling per request, allowing cold startup up to that ceiling before first output. Fail visibly, discard incomplete results and offer manual retry. Do not retry automatically. These are test settings, not service guarantees. The baseline cold maximum was 6.736 s at 4,096, the revised PoC warm-up took 7.686 s and the original 180-second timeout remains unexplained. The 240-second benchmark guard was never reached. Validate long outputs, cancellation, true first use, memory pressure and end-to-end latency before fixing thresholds. Extraction timeout remains undecided.

## Windows privacy checks

| Check | Observation and boundary |
| --- | --- |
| Runtime location | Created the missing %LOCALAPPDATA%\LearnoraAI directory on the fixed C drive outside the repository. Local application data matched the Windows known folder. No reparse points were found in the path. No overlap with the single detected registered or environment-reported sync root. Unregistered sync and backup agents were not ruled out. |
| Permissions | Verified the current user owns the directory. The protected access list has one current-user full-control rule inherited by files and subdirectories. A unique one-byte synthetic file inherited that rule, read back correctly and was removed. This does not test privileged access, a second account or application write paths. |
| Scoped isolation | The Ollama API listener was 127.0.0.1:11434. Active Windows firewall policy returned no program-specific filters for Ollama or llama-server. The account lacked firewall administration rights. No supported scoped block was established. No network or firewall settings changed. Loopback binding and disabled cloud features do not prove outbound isolation. |

Before private use, repeat location and access verification at write time and test fail-closed behavior for redirected, synced and shared roots. Trace database sidecars, upload spooling, temporary files, cleanup after interruption, logs, caches and deletion. In an authorized isolated test environment, block and monitor external connections and DNS for all components during startup, inference, missing-model failure and restart. Preserve Codex connectivity.

## Phase 4 entry

Proceed to design only after approval. Use synthetic data. Design the evidence flow, context budgeting, storage lifecycle, isolation boundaries, recovery and requirement-to-test mapping. Require independently prepared, unseen multi-page cases, human scoring of complete claims against excerpts and separate reporting of citation validity, factual support, answer coverage and abstentions. Repeat the unchanged SRS evaluation across configurations under consideration. The fresh PoC holdout missed a paraphrase and depended heavily on rule-based recovery. Design readiness does not authorize private use, implementation or release.
