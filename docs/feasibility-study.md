# Learnora AI technical feasibility assessment

Phase 3A · 13 December 2026 · Desktop assessment only

**Decision proposed:** Use this PC for controlled V1 trials. The hardware and language runtimes appear suitable. Ollama availability, actual inference speed, grounding quality and offline isolation remain unproven. No benchmark has run.

## Verified local facts

Windows CIM and registry queries, NVIDIA tools, executable version checks and Python metadata produced this snapshot. Free capacity varies with workload.

| Component | Observation |
| --- | --- |
| Windows | Windows 11 Home Single Language 26H2, x64, build 26300.10251 |
| CPU | Intel Core i5-12450H, 8 cores, 12 logical processors |
| RAM | 16 GiB installed across two modules, 15.71 GiB visible, 4.04 GiB available at sampling |
| Graphics | Intel UHD integrated graphics and NVIDIA GeForce RTX 2050, 4,096 MiB dedicated VRAM, 3,962 MiB free at sampling, compute capability 8.6, driver 610.78 |
| Disk | C drive, 233.94 GiB free of 455.50 GiB, shared by workspace and local application data |
| Development tools | Node.js 24.18.0, npm 11.16.0 via npm.cmd, Git 2.54.0.windows.1 |
| Python | 64-bit Python 3.13.7, SQLite 3.50.4 via sqlite3, Pydantic 2.11.7 metadata and importable pydantic-core 2.33.2 |
| Ollama | No CLI on PATH, default executable, matching uninstall entry or running Ollama process found. No gemma3:1b manifest at the default user path. Custom locations remain possible. |

## Compatibility evidence and risks

- **React and Vite.** Node satisfies the [Vite runtime requirement](https://vite.dev/guide/). Verify the selected React template, plugin versions and locked npm dependency tree together before relying on an offline build. Bundle assets locally.
- **FastAPI and SQLite.** [FastAPI](https://pypi.org/project/fastapi/), [Starlette](https://pypi.org/project/starlette/), [Uvicorn](https://pypi.org/project/uvicorn/), [python-multipart](https://pypi.org/project/python-multipart/) and candidate PDF reader [pypdf](https://pypi.org/project/pypdf/) advertise Python 3.13 support. These five packages were absent from the inspected interpreter's metadata. [Pydantic Core](https://pypi.org/project/pydantic-core/) publishes Windows x64 CPython 3.13 wheels. This does not establish a compatible locked set. In an approved isolated environment, resolve FastAPI's Starlette and Pydantic constraints together, check matching binary wheels and test imports, uploads and SQLite transactions. Prefer base Uvicorn over unnecessary native extras. If resolution fails, try compatible releases first. Consider Python 3.12 only with separate approval.
- **Windows inference.** The PC meets published [Windows](https://docs.ollama.com/windows) and [NVIDIA](https://docs.ollama.com/gpu) prerequisites. Verify actual GPU offload with Ollama during trials. Compare CPU-only operation if GPU use fails or memory is tight.
- **Model fit estimate.** The [Ollama 1B listing](https://ollama.com/library/gemma3:1b) shows an approximately 806 MB Q4_K_M artifact. Its size suggests a modest context may fit in 4 GiB VRAM. Runtime buffers and context cache add memory. The [Gemma 3 model specification](https://gemma.ai/models/gemma-3/) gives a 32K token ceiling for 1B. Effective context depends on configuration and must include prompts and output. Characters cannot predict exact token counts. Limited available host RAM raises paging risk.
- **V1 suitability hypothesis.** Text-only inference matches extracted PDF and TXT. Short summaries and direct questions are plausible. Long passages, conflicting evidence and abstention are higher risk. Compare bounded passages with full text where it fits. Verify source locations separately from claim support, disclose partial coverage and withhold unsupported answers. If quality falls short, revise passage selection or prompts and repeat evaluation before considering another model.
- **Privacy and extraction.** Small compressed PDFs can expand substantially. Check parser memory, upload spooling and temporary paths before private use. Apply [SRS privacy checks](requirements.md#privacy-verification-details) under %LOCALAPPDATA%\LearnoraAI. Loopback binding alone cannot prevent outbound connections. Test [Ollama local-only mode](https://docs.ollama.com/faq) with OLLAMA_NO_CLOUD=1 and observe traffic, including update attempts.

## Phase 3B benchmark protocol for approval

Use synthetic fixtures only. Follow the [SRS traceability rules](requirements.md#verification-and-traceability), [quality rubric](requirements.md#quality-checks-and-limits) and [measurement protocol](requirements.md#phase-3-feasibility-testing). These are proposed experiments, with no measured results or final performance targets.

1. **Freeze the environment.** Record the SRS configuration fields, fixture hashes, package versions, model digest, power mode and idle baseline. Use AC power, one request at a time and identical case order. Start with GPU auto-selection, 4,096 and 8,192 token contexts, 512 output tokens, temperature zero and a fixed seed where supported. Record actual settings and offload. Keep CPU comparisons otherwise identical.
2. **Document limits (FR-01–03).** Use PDF and TXT with 1,000, 10,000 and 30,000 normalized characters. Independently test 29,999/30,000/30,001 characters and valid low-text PDFs of 5,242,879/5,242,880/5,242,881 bytes. Include the SRS rejection cases and a mixed PDF. Check extracted text, page or paragraph identity, rejection cleanup and peak memory. Both limits remain provisional.
3. **Quality (FR-04–06, NFR-06).** Run both fixed English documents, ten answerable and five unsupported questions and both summaries twice per configuration. Include ambiguity, contradiction and evidence near the end. Keep complete per-run scores for valid citations, human-verified support, key-fact coverage and abstentions. Use the SRS negative control and proposed thresholds. Never discard failures.
4. **Latency and resources (NFR-05–06).** For each input size and operation run one unloaded and three warm trials for summaries and Q&A, and first plus three repeated extractions. Record wall time to completion or failure and time to first output if observable. Sample Windows process and system CPU/RAM and NVIDIA utilization/VRAM every second including Ollama workers. Record idle values, peaks, warm medians, failures and coverage. Flag missed short peaks and unavailable counters. Separate model-only timing from later end-to-end UI timing.
5. **Isolation and recovery (NFR-01–05, FR-07).** With external traffic blocked and monitored, check startup, local inference, missing model and restart. Require zero attempted external connections or DNS queries and loopback-only listeners. Inspect synthetic markers in logs and storage. Repeat with import, interruption, deletion and browser checks once the app exists. Mark unavailable workflows as not run.

**Exit decision.** Compare configurations against the SRS per run and report resource headroom, quality failures and latency distributions. Recommend limits, context, output budget and timeout only from evidence. Resolve local Ollama and model availability before inference trials. Full application acceptance remains a later verification task.
