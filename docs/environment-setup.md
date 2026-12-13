# Phase 3B controlled local setup

13 December 2026 · Windows x64 · Synthetic smoke tests only

## Installed and verified

- Installed the [official standalone Windows build](https://github.com/ollama/ollama/releases/tag/v0.40.22) of Ollama 0.40.22 in %LOCALAPPDATA%\Programs\Ollama. Verified archive SHA-256 against the release metadata before extraction (8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8). Added the directory to the user PATH. The CLI and local API reported the same version.
- Set Windows user variables OLLAMA_NO_CLOUD=1 and OLLAMA_HOST=127.0.0.1:11434 and applied them to the running server. Startup logs confirmed cloud disabled. The [standalone CLI](https://docs.ollama.com/windows) requires manual startup after reboot. In a fresh PowerShell session with the updated environment, run `ollama serve` if the service is stopped. No startup task was added.
- The initial model list was empty. One explicit pull installed gemma3:1b, 806,067,407 bytes, digest 97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c. Local model metadata reported Gemma 3, 999.89M parameters, GGUF Q4_K_M. Model storage uses the Ollama default outside the repository.
- Created backend/.venv with Python 3.13.7 and installed PyPI wheels. FastAPI 0.168.0, Uvicorn 0.56.0, python-multipart 0.0.34 and pypdf 7.3.1 imported successfully. Dependency checks, FastAPI multipart detection and an in-memory one-page PDF write/read passed. [Pinned versions](../backend/requirements.txt) include transitive dependencies. No application endpoints were built or tested.
- Git ignored the virtual environment and synthetic private, data and SQLite sidecar paths. The dependency file remains trackable. Keep all private runtime content under %LOCALAPPDATA%\LearnoraAI after verifying access and sync restrictions. No private documents were used.

## Smoke observations

The local API at http://127.0.0.1:11434/api responded to version, tags, show, generate and ps requests. With temperature zero and a 4,096-token context, the first generation timed out at the client after 180 seconds during initial setup. The cause remains unresolved. A retry on the loaded model correctly answered that the synthetic study club meets Tuesday in room Cedar.

The short reply yielded only two GPU samples. A longer synthetic repetition request produced 167 tokens and omitted the room in some lines. This checks device activity only. NVIDIA samples at 100 ms intervals showed utilization rising from 0% to 91% peak during the request. Device memory stayed at 939 MiB from the loaded baseline to sampled peak. Ollama reported 879,818,178 bytes in VRAM and logs confirmed 27/27 layers offloaded. System RAM in use rose from 11,675 to 11,681 MiB at sampled peak. These are whole-device and system readings, not per-request allocations.

After inference, both server and runner listeners were loopback-only. Cloud features were disabled and the local model inventory remained identical before and after successful generation. No cloud fallback or extra installed model was observed. Setup required internet access. These checks cannot rule out every outbound attempt or partial download.

## Before private use

Phase 3C should investigate cold startup, test with external traffic blocked and monitored, check missing-model behavior without pulling, and run the [feasibility protocol](feasibility-study.md#phase-3b-benchmark-protocol-for-approval). The setup server used a temporary diagnostic log for synthetic tests. Restart without temporary log redirection and verify log privacy before any private use. Keep performance and document limits provisional.
