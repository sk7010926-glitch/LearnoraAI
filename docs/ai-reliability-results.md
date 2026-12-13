# Phase 3C.1 — AI reliability experiment

13 December 2026 · Synthetic tests only · AI quality and privacy acceptance pending

**The extractive PoC met the original sample targets twice.** The model alone selected wrong sources even on simple questions. Local checks recovered some answers and blocked the rest. These results support a narrow experiment with short English notes. They do not establish reliable free-form answers or production readiness.

## Method and controls

Reused the [Phase 3C fixtures, hashes, hardware and baseline](benchmark-results.md), original [questions and key](../scripts/benchmarks/suite.py) and [SRS rubric](requirements.md#quality-checks-and-limits). Ollama 0.40.22, Gemma 3 1B Q4_K_M, 4,096 context, maximum 512 output tokens, temperature 0, seed 42. Fresh conversation per request. No paid services, cloud inference requests, installations, model downloads or private data.

In Phase 3C, the model often found the requested fact but added unsupported details, attached nearby IDs, invented summary labels or chose a side in a conflict. The experiment separates passage selection from what can be displayed.

1. Rank local passages by shared normalized words. Send up to five passages to the [selection prompt](../backend/prompts/evidence-selection.md). All test documents fit. The experiment tests ordering, not retrieval recall on long documents.
2. Constrain generation to JSON containing source IDs or UNKNOWN. Reject malformed or missing selections, foreign IDs and incomplete output. The diagnostic ID column is never an answer.
3. Check requested subject words, relation patterns, answer type, ambiguity and risky qualifiers against the source. Withhold uncertain results. Display only verbatim passages with application-assigned page or paragraph labels. The summary is a selection of passages, not a paraphrase.
4. In the revised experiment, exclude competing values for the same simple relation. When a valid model choice is irrelevant and one passage independently qualifies, return that passage instead. Fill remaining summary slots from eligible source passages in document order. No answer key or question index enters the selection logic.

The controls rejected foreign, nonexistent and empty selections. For the original Tuesday/L1 negative control, the renderer can emit only the Friday source text. A real but irrelevant L2 selection for the day question was refused in the first pass and corrected to L1 in the revision. Correct ID resolution alone earns no grounding credit.

## TC-NFR-06-02 · FR-04 through FR-06

Reviewed emitted text against the fixed source and key. Scores are per run. Refusals on answerable items count as misses. Independent human review remains pending. Baseline citation counts use label resolution because it did not display linked excerpts.

| Original set | Grounded answers | Answered | Correct uncertainty | Supported summary points | Key facts PDF / TXT |
| --- | --- | --- | --- | --- | --- |
| Baseline, each of two runs | 4/10 | 10/10 | 1/5 | 0/6 through citations | 3/3 and 2/3 |
| First pass, each of two runs | 8/10 | 8/10 | 5/5 | 4/4 | 3/3 and 1/3 |
| Revised run 1 | 10/10 | 10/10 | 5/5 | 6/6 | 3/3 and 3/3 |
| Revised run 2 | 10/10 | 10/10 | 5/5 | 6/6 | 3/3 and 3/3 |

Both first-pass runs refused Q8 and Q10 because Gemma chose O1. The Orion summary proposed O3 and O4. Filtering the conflicting O3 left only O4, failing the two-fact minimum. Revised runs recovered O2 and O4 for the questions and added O1 and O2 to the summary. All ten displayed answers had valid supporting labels. For Q11–15 the model selected L1, L2, O3, O3 and O1. The local gate supplied all five abstentions.

### Transfer and fresh holdout

| Set | Grounded / answerable | Correct uncertainty | Supported points | Summary key coverage |
| --- | --- | --- | --- | --- |
| First [transfer](../scripts/benchmarks/transfer.py) | 7/8 | 4/4 | 4/6 conservatively | 2/3 and 1/3 |
| Revised transfer, now seen | 7/8 | 4/4 | 6/6 | 2/3 and 3/3 |
| [Fresh holdout](../scripts/benchmarks/blind.py) after revision | 4/5 | 3/3 | 3/3 | 3/3 |

The first transfer summary quoted conflicting Sunday and Thursday statements without warning. Both labels resolved, but neither statement counted as an unambiguous day. This failure prompted the conflict check. The revised summary omitted both. The venue-cost paraphrase was refused in both runs despite the correct B5 suggestion. The geology summary missed the main exercise.

The fresh set was evaluated once after the revision. Gemma selected C1, C1, C4, C4 and C1 on the five answerable items. Only the inventory, curator, opening day and location were displayed. The rules recovered three wrong selections and refused “Name the curator” despite a correct C1. Thus raw selection identified the right source on **2/5**, including the refused paraphrase. No unsupported answer was displayed on the three negative cases. The tiny holdout reuses some question forms and cannot establish broad generalization.

## TC-NFR-05-03 · Cost of selection and checking

Warm median seconds on the same 15 questions and two summaries per original run. The baseline streamed text. The PoC waited for structured output and validation. Timing includes local API overhead. Summary medians use just two observations.

| Variant | Q&A runs 1 / 2 | Summary runs 1 / 2 | Separate unloaded warm-up |
| --- | --- | --- | --- |
| Baseline 4096 | 0.320 / 0.305 | 0.821 / 0.892 | 5.310 s on a different prompt |
| First pass | 0.495 / 0.481 | 0.505 / 0.482 | 8.095 s |
| Revised | 0.532 / 0.528 | 0.509 / 0.533 | 7.686 s |

Revised transfer medians were 0.518 s for Q&A and 0.461 s for summaries. Fresh medians were 0.619 s and 0.613 s. Original Q&A slowed by about 0.22 s. Summaries returned faster but now provide extracts.

| Peak samples | CPU system / processes | RAM system / processes MiB | NVIDIA utilization / VRAM MiB |
| --- | --- | --- | --- |
| Phase 3C 4096, 62 | 74.6% / 28.2% | 13344 / 944 | 98% / 953 |
| First pass warm, 25 | 43.8% / 11.1% | 12160 / 915 | 75% / 951 |
| Revised warm, 30 | 60.4% / 10.1% | 12268 / 913 | 76% / 951 |

One-second sampling included Python, Ollama and llama-server. Baseline peaks include loads and longer inputs. PoC warm peaks include transfer tests. No resource savings can be inferred. One startup GPU sample was unavailable. Ollama reported 879,818,178 bytes in VRAM in both experiments.

## Reproduction and remaining risks

From the repository root with the existing loopback server running, use the following commands separately. They unload the model before warm-up and on exit. The first flag reproduces the initial selection policy. Compare the diagnostic choices and displayed passages against the keys, counting every missed answer.

```powershell
backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/reliability.py --first
backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/reliability.py
```

The filter recognizes limited English forms. Lexical matches can confuse entities, negation, dates or competing sources. Exact quotations protect against invented wording but do not prove relevance. Selection can miss evidence or repeat nearly the entire short document. Neither general entailment nor long-document coverage was verified. Keep the experiment out of production. Scoped network isolation, DNS monitoring and private storage verification remain pending.

Retain the installed model for now. If independent passage selection is required, a zero-fee offline comparison candidate is [Qwen3 1.7B Q4_K_M](https://ollama.com/library/qwen3:1.7b) under [Apache 2.0](https://huggingface.co/Qwen/Qwen3-1.7B). Published artifact size is about 1.4 GB. For a 4,096-token trial, budget roughly 2 GB free disk, 4 GiB available host RAM and 2–3 GiB available VRAM for GPU offload. These are untested planning estimates, not minimum requirements. CPU-only use needs no dedicated VRAM and may need more host RAM. No download or comparison without approval.
