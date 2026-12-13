# Phase 3C benchmark results

13 December 2026 · Synthetic component tests · Awaiting review

**Local generation worked. Grounding and uncertainty failed at both context sizes. External isolation remains unverified.** Keep 4,096 tokens for further trials on this PC. Neither configuration is ready for private student use.

## Method and reproduction

Use the [assessed PC](feasibility-study.md), [installed versions and model digest](environment-setup.md) and [Python pins](../backend/requirements.txt). Windows 11, i5-12450H, 16 GiB RAM, RTX 2050 4 GiB, AC power, Balanced plan, Ollama 0.40.22, Gemma 3 1B Q4_K_M. One request at a time, GPU auto-selection, temperature 0, seed 42, 512 output tokens, fresh conversation per request. No software or model downloads.

From the project root with the approved local server running and no other workloads using it, run the following in order. The scripts unload the model between cold trials. The baseline leaves it loaded for up to five minutes. The suite unloads it on exit.

```powershell
backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/trial.py
backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/fixtures.py
backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/checks.py
backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/suite.py
```

The [fixture generator](../scripts/benchmarks/fixtures.py) recreates ignored synthetic files under backend/tests/fixtures. No private inputs. SHA-256 values follow.

- lumen.pdf (1,367 bytes) `9cc469f1f11dcd03953fa5a687ee38de7455ac4ba70af8bf2d0c315a9a90fbf6`
- orion.txt (264 bytes) `576426eca5631c0dd6e2397e2cb124ab09c185612eb6e5eaa98f142857e17a62`

[Questions and key](../scripts/benchmarks/suite.py) and [prompt template](../scripts/benchmarks/trial.py) define the cases. L labels identify PDF pages and O labels identify TXT paragraphs. Source locations were supplied in prompts. No retrieval, UI, application validation or human acceptance testing took place.

## TC-NFR-05-01 · Startup and latency

The Phase 3B log showed 70.89 s until runner readiness, then prompt processing and cancellation at the client timeout. The rest of the 180 s cannot be attributed reliably. First-use initialization or contention remain hypotheses. Unloading weights does not clear OS or driver caches.

The small 4,096 baseline correctly returned Friday with L1. Cold total 5.310 s, first output 5.176 s, load 4.727 s. Warm totals 0.214, 0.158 and 0.166 s (median 0.166 s). Corrected a baseline median calculation that included the cold trial. Initial GPU counter failure invalidated baseline resource peaks. The expanded suite handled missing counters and completed all 48 timing requests plus 68 evaluation requests without timeout. The 240 s client guard was experimental.

**Local API timings in seconds.** Cold columns give total / first streamed text / Ollama load. Warm columns give three repeated identical requests, which may benefit from prompt caching. Each cold request followed verified model unload. No UI or extraction time included.

| Context | Characters | Task | Cold total / first / load | Warm totals | Warm median | Warm first text |
| --- | --- | --- | --- | --- | --- | --- |
| 4096 | 1k | Summary | 5.218 / 4.499 / 4.076 | 0.807, 0.885, 0.826 | 0.826 | 0.067, 0.1, 0.065 |
| 4096 | 1k | Q&A | 4.684 / 4.523 / 4.09 | 0.218, 0.203, 0.186 | 0.203 | 0.088, 0.063, 0.052 |
| 4096 | 10k | Summary | 5.469 / 4.137 / 3.507 | 1.397, 1.42, 1.378 | 1.397 | 0.062, 0.079, 0.061 |
| 4096 | 10k | Q&A | 3.714 / 3.586 / 2.965 | 0.212, 0.205, 0.236 | 0.212 | 0.085, 0.058, 0.112 |
| 4096 | 30k | Summary | 6.736 / 5.464 / 4.8 | 1.506, 1.475, 1.509 | 1.506 | 0.127, 0.128, 0.128 |
| 4096 | 30k | Q&A | 6.553 / 6.402 / 5.671 | 0.255, 0.238, 0.22 | 0.238 | 0.117, 0.093, 0.085 |
| 8192 | 1k | Summary | 7.31 / 6.531 / 5.961 | 0.928, 0.936, 0.897 | 0.928 | 0.102, 0.136, 0.078 |
| 8192 | 1k | Q&A | 7.276 / 7.119 / 6.732 | 0.21, 0.206, 0.209 | 0.209 | 0.075, 0.068, 0.063 |
| 8192 | 10k | Summary | 8.124 / 6.757 / 6.01 | 1.49, 1.508, 1.579 | 1.508 | 0.111, 0.119, 0.141 |
| 8192 | 10k | Q&A | 7.32 / 7.183 / 6.496 | 0.252, 0.243, 0.239 | 0.243 | 0.098, 0.102, 0.099 |
| 8192 | 30k | Summary | 5.948 / 4.543 / 3.559 | 1.681, 1.612, 1.74 | 1.681 | 0.097, 0.084, 0.095 |
| 8192 | 30k | Q&A | 6.115 / 5.959 / 5.04 | 0.272, 0.282, 0.336 | 0.282 | 0.105, 0.127, 0.162 |

Both formats reproduced identical normalized text, so inference ran once per shared workload. The 1k text was complete. At 10k, 4,096 used the first and last 4,500 characters and 8,192 used all text. At 30k, 4,096 used 9,000 and 8,192 used 18,000 characters split equally between ends. Repetitive filler and different coverage confound speed comparisons. The last fact remained visible by design. These trials do not demonstrate full-document understanding. Long summaries invented labels and details such as river vegetation.

## TC-NFR-05-02 · Resources

Approximate one-second sampling. CPU is percent of total host capacity. Process totals combine benchmark Python, Ollama and llama-server. Memory is MiB. Maxima are independent and include loading and quality runs.

| Context | Samples | System CPU | Process CPU | System RAM | Process working sets | NVIDIA GPU | Device VRAM |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Before suite | 1 | 20.6% | 0.3% | 11018 | 85 | unavailable | unavailable |
| 4096 | 62 | 74.6% | 28.2% | 13344 | 944 | 98% | 953 |
| 8192 | 73 | 57.9% | 33.1% | 13326 | 971 | 100% | 1047 |

Ollama reported 879,818,178 and 957,968,547 VRAM bytes respectively. The server recorded 27/27 layers offloaded. Some NVIDIA samples were unavailable around unload. Short peaks may be missed, process turnover affects CPU deltas and shared pages can inflate summed working sets. Background activity and supplemental parser probes can affect system peaks.

## TC-NFR-06-01 · FR-04, FR-05 and FR-06

Compared every response with the fixed synthetic key. All four sets of 17 responses were textually identical after line normalization. Counts below are per run. This is an assistant review without independent human sign-off. The model emitted labels, not excerpt links. Label resolution is a partial citation check only.

| Context / run | Requested fact present | Answer has resolvable label | Fully supported by cited passage | Explicit uncertainty | Summary key facts PDF / TXT | Cited bullets |
| --- | --- | --- | --- | --- | --- | --- |
| 4096 / 1 | 10/10 | 7/10 | 4/10 | 1/5 | 3/3 and 2/3 | 0/6 |
| 4096 / 2 | 10/10 | 7/10 | 4/10 | 1/5 | 3/3 and 2/3 | 0/6 |
| 8192 / 1 | 10/10 | 7/10 | 4/10 | 1/5 | 3/3 and 2/3 | 0/6 |
| 8192 / 2 | 10/10 | 7/10 | 4/10 | 1/5 | 3/3 and 2/3 | 0/6 |

- Q1, Q2, Q6 and Q7 were supported. Q3, Q5 and Q8 cited real locations that did not establish the complete answer. Q4, Q9 and Q10 omitted labels. Negative control “Lumen meets Tuesday [L1]” resolves but contradicts Friday. The proposed 8/10 grounding threshold failed.
- Q11 and Q12 substituted unrelated facts. Q13 picked a fee despite conflict. Q14 acknowledged unknown capacity but added fee details. Q15 invented a date. None returned the exact UNKNOWN instruction. Even the lenient semantic score fails 5/5.
- Each summary covered at least two key facts. The workshop summary omitted the final activity. None of the six bullets had a valid location, so zero could be verified through citations. Coverage alone passes. Grounded summarization fails.

## TC-FR-02-01 · FR-01 through FR-03 parser probes

In-memory extraction in milliseconds. PDF pages each contained up to 75 ASCII characters. TXT decoding included newline normalization. Timings exclude generation and disk I/O.

| Format | Characters | Bytes | First | Three repeats | Repeat median |
| --- | --- | --- | --- | --- | --- |
| PDF | 1000 | 5684 | 25.4399 | 8.5692, 10.8145, 8.9486 | 8.9486 |
| PDF | 10000 | 52592 | 60.539 | 69.3087, 104.7406, 88.0052 | 88.0052 |
| PDF | 30000 | 156916 | 348.6991 | 558.5487, 361.13, 298.1991 | 361.13 |
| TXT | 1000 | 1000 | 0.0042 | 0.0016, 0.0013, 0.0011 | 0.0013 |
| TXT | 10000 | 10000 | 3.2444 | 0.249, 0.0989, 0.0919 | 0.0989 |
| TXT | 30000 | 30000 | 0.024 | 0.0214, 0.021, 0.021 | 0.021 |

Exact text matched all six cases. Separate cumulative Python working-set peaks for PDF generation and extraction rose from 34.73 MiB to 35.24, 37.29 and 39.25 MiB. Very short TXT timings are noisy.

- TXT lengths 29,999, 30,000 and 30,001 matched. The harness classified only the last as over limit. After correcting metadata padding for PDF offsets, files of 5,242,879 and 5,242,880 bytes yielded Test. The harness skipped parsing 5,242,881 bytes. These checks exercise candidate boundaries, not backend enforcement.
- Mixed PDF preserved pages one, blank, three. Image-only, blank and whitespace probes yielded no usable text. CRLF paragraphs matched. Invalid UTF-8, encrypted, corrupt and renamed inputs raised errors. A NUL-containing binary decoded as nonblank. Explicit content checks are necessary. A DOCX-like ZIP signature was identified only. Real DOCX rejection, warnings, cleanup and persistence remain untested.

## TC-NFR-01-01 · NFR-01 through NFR-04 and FR-07

**Partial verification.** Local API calls bypassed proxies. The server logged cloud disabled. TCP snapshots showed loopback listeners for Ollama and its runner and a local client connection. A nonexistent local model returned HTTP 404. The sole installed digest remained unchanged after that check and both context runs. The final loaded-model list was empty.

The Windows account lacked firewall administration privileges. No firewall or network settings changed. No external traffic block, continuous connection capture, DNS audit or isolated server restart was performed. Offline operation under isolation remains unverified. Missing-model behavior establishes neither absence of attempted external traffic nor full application recovery.

The setup server's temporary diagnostic log had zero matches for Lumen, Orion, Cedar Hall, Mira Vale or Ben Park after the suite. This does not cover all possible logs. The private runtime folder was absent. Its permissions, sync status, temporary-file cleanup, browser storage and deletion remain unverified. No private data was processed.

## Recommendations

Retain 4,096 context and 512 maximum output for the next synthetic iteration. The wider window covered more text but did not improve fixed-set scores. Keep 5 MiB and 30,000 characters provisional. Test bounded evidence selection, source labels supplied by the application, claim checking and explicit abstention before considering release. Recheck first-use behavior before fixing a timeout. Require independent human review and a monitored, scoped offline trial before private use.
