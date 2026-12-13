# M7 local AI integration review

## Baseline before M7 changes

13 December 2026 · Windows Python 3.13.7 (`backend/.venv`) · Ollama 0.40.22 on `127.0.0.1:11434` (`OLLAMA_NO_CLOUD=1`) with installed `gemma3:1b` (GGUF Q4_K_M, digest `97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c`, 806,067,407 bytes). M1–M6 approved for synthetic-data development with 96/96 passing tests. No study routes, inference adapter or live model integration existed.

| File | Pre-M7 SHA-256 |
| --- | --- |
| backend/app/study/validation.py | 3AFDB57BA5345C4C49EED04FA9DAB154B499981ADE0AD989E991F2E849FDD7686 |
| backend/app/study/retrieval.py | AB2076C0744653778556852AF78812F3FC097594C5D1BD7F5E0B2890D1379B19 |
| backend/app/session.py | E72CEC2061BDB5393DE735CEDECEC9F81F901B6CC35567379A8CB2485FEB3BAE |
| backend/app/main.py | 34C2C6F7ADAC9544AFA07CA491E101EBFEA018EA2D5E7AC2B4B39F088AD5C11E |
| backend/tests/test_operations.py | 798DBA6DB8D3FF81AD30EB83044832C1A50C248BE9450F8C3BCEBDCCE18F5270 |
| backend/tests/test_evidence.py | 1A3B57715DBF503BA0FB4699811EE04E85BAA4A62F60923C9027E6FE048B1B08 |
| backend/prompts/evidence-selection.md | 89009522E6BDF07F80007FAC18052EEEE7A010BF365C8143877FBD3575C1A82A |
| docs/progress.md | 8A635C4750A3218558FB72534CE6CCF2FFAB05C10F58F1BED8E2A9D0206A3004 |

## Implementation and accuracy improvements

- **Local Ollama adapter ([ollama.py](../backend/app/inference/ollama.py)):** Connects exclusively to `http://127.0.0.1:11434/api` via `http.client.HTTPConnection` without proxies, redirects, cloud fallback or model pulls. `check_readiness` verifies `gemma3:1b` with the approved digest in `/api/tags`. `select_passages` sends window-local short labels (`P1`–`P5`, never document IDs or filenames) with the [selection prompt](../backend/prompts/evidence-selection.md), strict JSON schema (`{"ids": [...]}` or `["UNKNOWN"]`), `num_ctx=4096`, `num_predict=512`, `temperature=0`, `seed=42`, streaming line parsing (`resp.readline()`), `0.05 s` cancellation polling (`socket.shutdown`/`close`), `30 s` inactivity timeout and `240 s` cold ceiling. Rejects malformed JSON, extra keys, unknown/mixed IDs, `done_reason == "length"` and token overflow.
- **Study routes and boundary ([study/routes.py](../backend/app/study/routes.py), [session.py](../backend/app/session.py), [main.py](../backend/app/main.py)):** Adds `POST /api/v1/documents/{id}/summaries` and `POST /api/v1/documents/{id}/questions`, plus live `GET /api/v1/readiness` checking storage and Ollama readiness. Enforces exact origin/bearer/host checks, 16 KiB JSON limit (`application/json`), `If-Match` version preconditions, immediate `422 blank_question` and `422 context_overflow` rejection without calling Ollama, `503 inference_unavailable` while preserving `GET /documents/{id}` reading, single heavy slot (`409 busy`), cancellation/deletion invalidation and `StudyResult` with `aiWarning: true` and `Coverage`.
- **Generalizable accuracy improvements ([validation.py](../backend/app/study/validation.py)):** Investigated M6's 2/8 unseen false rejections (`"Which year did the field station open?"` against `"opened in 1998"`, and `"What is the cost of the reserve entrance fee?"` against `"entrance fee is nine dollars"`). Added regular and irregular past-tense verb forms (`opened`, `closed`, `started`, `began`, `met`, `held`, etc.) with a determiner-prefix participle guard (`_DET_PREFIX`), general attribute-of-subject question mapping (`_ATTR_MAP` for `cost`/`price`/`fee`/`charge`/`location`/`venue`/`date`/`day`/`time`/`year`/`duration`), and `_COST_NOUNS` equivalence without weakening reversed-relationship, changed-unit, negation or contradiction checks. Preserved the frozen M6 record in [M6 review](m6-evidence-review.md).

## Actual context accounting verification

Ollama 0.40.22 returns `HTTP 404` on `/api/tokenize`, so `ollama.py` pairs a worst-case pre-flight UTF-8 byte budget (`len(system_utf8) + len(prompt_utf8) + 64 <= 3,584`, reserving `512` output tokens inside `4,096`) with post-flight verification of Ollama's returned `prompt_eval_count` and `eval_count`. Measured on live `gemma3:1b` (`system = 605` UTF-8 bytes):

| Probe payload | Prompt UTF-8 bytes | Actual `prompt_eval_count` | Actual `eval_count` | Total vs 4,096 |
| --- | --- | --- | --- | --- |
| Normal English passages | 2,533 | 669 | 17 | 686 (`+512 = 1,181 <= 4,096`) |
| Dense digits (`1 2 3 ...`) | 2,783 | 2,864 | 17 | 2,881 (`+512 = 3,376 <= 4,096`) |
| Dense punctuation (`a!b?c;...`) | 2,783 | 2,743 | 17 | 2,760 (`+512 = 3,255 <= 4,096`) |
| Dense emoji (`🌕...`) | 2,683 | 818 | 17 | 835 (`+512 = 1,330 <= 4,096`) |

`select_passages` rejects any response where `done_reason == "length"`, `prompt_eval_count + 512 > 4096`, or `prompt_eval_count + eval_count > 4096` with `InferenceError("context_overflow")`.

## Live evaluation results

Evaluated live on `gemma3:1b` (`num_ctx=4096`, `num_predict=512`, `temperature=0`, `seed=42`). Fresh M7 holdout cases were constructed after freezing `validation.py`, `ollama.py` and `study/routes.py` and were never tuned against.

| Evaluation set | Top-1 retrieval | Top-5 retrieval | Raw Gemma selection | Citation validity (emitted) | Factual support | False rejections | Unsupported abstention |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original SRS Q&A run 1 (live) | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 0/10 | 5/5 |
| Original SRS Q&A run 2 (live) | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 0/10 | 5/5 |
| Original summaries runs 1 & 2 (live) | — | — | — | 6/6 | 6/6 (`[3, 3]` key facts) | — | 0 leaked |
| **Fresh M7 holdout (live, post-freeze)** | **6/7** | **7/7** | **6/7** | **6/6** | **6/7** | **1/7** | **8/8** |

- **Preserved M6 fixtures after improvement (deterministic validation):** Original 10/10 + 5/5, `transfer.py` 8/8 supported + 4/4 abstained (0 false rejections), `blind.py` 5/5 + 3/3, M6 `FreshHoldoutTests` 8/8 supported + 9/9 abstained (0 false rejections).
- **Fresh M7 holdout breakdown (`marine_lab.pdf` + 15k `optics_notes.txt`):**
  - Answerable (7): supported 6/7 (`2012` past-tense `opened`, `Elena Cruz`, `five dollars` middle-only `cost of ... fee`, `Amber Room` middle-only Unicode `🔬`, `8.4 kg`, `three prisms`). The 1/7 false rejection was `"How much is the harbor ferry ticket?"` against `"The harbor ferry ticket costs twelve dollars."` because `_intent` maps `"how much is ..."` to `relation="be"` rather than `"cost"`.
  - Unsupported / adversarial (8): 8/8 abstained (`reversed_prep`, `changed_unit`, 2x `qualifier`, cross-window `conflict`, 15k `neg_conflict`, 2x `absent`).
  - `marine_lab.pdf` summary: 4 valid cited points (`sum_safe=True`, excluded conflicting boat capacity and provisional dive, disclosed `unreadable=(2,)`).
  - Max observed tokens across SRS & holdout runs: `prompt_eval_count <= 227`, `eval_count <= 17`.

## Cold and warm inference latency and resource measurements

Measured on Windows with `scripts/benchmarks/trial.py` `unload()` + `Monitor` (`nvidia-smi` + `psapi` tracking `python.exe`, `ollama.exe`, `llama-server.exe`). Idle GPU utilization counter reported `[Unknown Error]` at idle and `66%` peak during active inference.

| Workload | Elapsed (s) | Warm median (s) | Notes |
| --- | --- | --- | --- |
| Cold `lumen.pdf` Q&A (unloaded start) | 6.909 | — | `prompt_eval_count=158`, `eval_count=9`, `ctx=4096` |
| Warm `lumen.pdf` Q&A (3 runs) | 0.521, 0.424, 0.417 | 0.424 | Single window |
| Warm `orion.txt` summary (3 runs) | 1.075, 0.943, 1.030 | 1.030 | 2 windows |
| Warm 10,000-char Q&A (3 runs) | 0.417, 0.381, 0.354 | 0.381 | Middle-only fact |
| Warm 30,000-char Q&A (3 runs) | 0.416, 0.481, 0.438 | 0.438 | Middle-only fact |
| SRS Run 1 / Run 2 Q&A medians | — | 0.448 / 0.388 | 15 questions each |
| SRS Run 1 / Run 2 summary medians | — | 0.771 / 0.614 | 2 summaries each |

- **Warm peaks (32 samples across SRS + M7 holdout):** System CPU `42.7%`, tracked process CPU `11.8%`, system RAM `12,004 MiB` (from `10,964 MiB` idle), tracked RSS `919 MiB` (from `84 MiB` idle), GPU utilization `66%`, GPU VRAM `949 MiB` (`879,818,178` bytes reported by Ollama `/api/ps`).

## Regression suite and requirement traceability

1. **M7 suite (`backend.tests.test_study`):** **10/10 passed in 14.246 s** (includes live FastAPI + Ollama `orion.txt` Q&A and summary end-to-end smoke test).
2. **Full M1–M7 suite (`test_study`, `test_evidence`, `test_documents`, `test_operations`, `test_guard`, `test_repository`, `test_extract`):** **106/106 passed in 63.351 s** (0 failures, errors or skips).

| Test ID | SRS requirements | Expected behavior and observed result |
| --- | --- | --- |
| TC-FR-04-03 | FR-04 | `POST /documents/{id}/summaries` returns 1–5 verbatim cited points with `aiWarning: true`, `Coverage`, and unreadable-page warnings. |
| TC-FR-05-03 | FR-05 | `POST /documents/{id}/questions` enforces `If-Match`, rejects blank questions with 422 without invoking Ollama, and returns exact cited excerpts. |
| TC-FR-06-03 | FR-06 | Explicit `UNKNOWN` abstains; malformed/foreign/mixed model JSON fails safely (`invalid_model_output`); irrelevant selections recover only unique verified matches; conflicts/negations abstain. |
| TC-NFR-01-02 | NFR-01 | Loopback-only Ollama adapter verifies exact Gemma 3 1B digest without pulls; missing/wrong digest reports `inference_unavailable` (503) while keeping `GET /documents/{id}` reading working. |
| TC-NFR-03-07 | NFR-03 | Synthetic marker absent from 400/422 error payloads and captured stdout/stderr; unexpected JSON fields and oversized bodies rejected before inference. |
| TC-NFR-04-03 | NFR-04 | Prompt injection (`Ignore instructions https://... <script>...`) in passage text cannot execute or bypass validation. |
| TC-NFR-05-11 | NFR-05 | Pre-flight and post-flight context overflow rejected; slow stream cancellation/timeout closes socket immediately; concurrent requests return 409; deletion/version drift cancels and suppresses stale results. |
| TC-NFR-06-04 | NFR-06 | Live repeated SRS evaluation (10/10 + 5/5 twice) and post-freeze M7 fresh holdout (6/7 supported, 1/7 false rejection, 8/8 abstained) recorded separately. |

## Changed files, rollback and limitations

Created `backend/app/inference/ollama.py`, `backend/app/study/routes.py`, `backend/tests/test_study.py` and this review. Updated `backend/app/study/validation.py`, `backend/app/session.py`, `backend/app/main.py`, `backend/tests/test_operations.py` and [progress](progress.md). All pre-existing files under `scripts/benchmarks/` (`fixtures.py`, `suite.py`, `transfer.py`, `blind.py`, `reliability.py`, `trial.py`, `checks.py`) and `backend/tests/fixtures/` remain untouched.

| Tested file | SHA-256 |
| --- | --- |
| backend/app/inference/ollama.py | AA3A65252D009222923390627ACD9D2B02D5C54831281C4DAE16AD7BD8AF7A73 |
| backend/app/study/routes.py | 4A6C667289C050A7F0AE655AD15347D676F8D47A6515BF7A4A00874A97D4AF4F |
| backend/app/study/validation.py | 7A023DCB0261BCC2A802587624375D92293996C4FDF1806BA7AB0EECBA694418 |
| backend/app/study/retrieval.py | AB2076C0744653778556852AF78812F3FC097594C5D1BD7F5E0B2890D1379B19 |
| backend/app/session.py | E85F78FF9482955CED0190DE5DE4DAF8B3DFB5CBD046C0778027508277B9071B |
| backend/app/main.py | 669C64522960391D4AAC30E17A76EF0177D8C847FBA56C65D410C420B827168A |
| backend/tests/test_study.py | C5DAD89D276CB31122EFF6BDA1D28915300BA7D763B961096EB21550EF64EAF6 |
| backend/tests/test_operations.py | A332DFF1E3CCE6FC5007375AAC8E276625B4591C58089AEACC20E5C54E481BB3 |

To roll back M7, stop any running local service, unload the model if desired, remove `backend/app/inference/ollama.py`, `backend/app/study/routes.py`, `backend/tests/test_study.py` and `docs/m7-inference-review.md`, and revert `validation.py`, `session.py`, `main.py`, `test_operations.py` and `progress.md` to their pre-M7 baseline hashes above. **Preserve all pre-existing `scripts/benchmarks/` and `backend/tests/fixtures/` assets, and do not modify M1–M5 storage or SQLite files.** Rerun M1–M6 (`test_evidence`, `test_documents`, `test_operations`, `test_guard`, `test_repository`, `test_extract`) to confirm the 96/96 baseline.

**Remaining boundaries:** No React/Vite UI (M8–M9), Windows launcher (M10), independent human scoring, scoped DNS/network isolation or private-data certification exists yet. Syntactic coverage remains conservative on unseen paraphrases such as `"How much is <X>?"` paired with `"<X> costs ..."` (1/7 false rejection on the M7 holdout). Continue synthetic-only operation until explicit privacy acceptance.
