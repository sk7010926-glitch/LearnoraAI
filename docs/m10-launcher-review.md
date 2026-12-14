# M10 Windows Application Launcher review

## Baseline and scope

The user conditionally approved M9 for synthetic-data development and authorized M10 on 14 December 2026. Git HEAD remained `a72145b`; the uncommitted M8 and M9 increments are preserved in the working tree and their reviews. M10 changes `backend/app/main.py` and `backend/app/session.py`; adds `backend/tests/test_production_assets.py`, `frontend/tests/packaged-browser.mjs`, and `scripts/launcher-lib.ps1`, `start-learnora.ps1`, `stop-learnora.ps1`, `install-learnora-shortcuts.ps1`, and `test-launcher.ps1`. No dependency, model, prompt, database schema, frontend source, or frozen evaluation changed for M10.

## Launcher and production origin

Two current-user Desktop shortcuts, **Learnora AI** and **Exit Learnora AI**, were installed. The Start shortcut uses the local Windows PowerShell script and opens the default browser at `http://127.0.0.1:8000/` after the app is ready. It requires no administrator privileges. The signed-in account was verified as a standard user. Its Desktop is under OneDrive; the shortcuts contain only local script paths. Project files, browser profile, and guarded application storage remain outside that Desktop.

The controller holds a per-user named mutex and stop event. A repeated click opens the verified running app without starting another backend or model process. Before launch it checks the pinned virtual environment, built `frontend/dist/index.html`, and port 8000. It refuses occupied or non-loopback app ports. The backend starts as an owned child in `--production` mode and serves only the built React assets plus the existing API from one loopback origin. Vite is absent at runtime. Public asset GETs have exact host, peer, origin, Fetch Metadata and no-body checks; API session, bearer, ETag, upload and deletion controls remain unchanged. Production responses use `no-store`, a restrictive Content Security Policy, and the existing privacy indicator in the frontend.

For Ollama, the launcher checks the listener is bound only to `127.0.0.1:11434`, the executable path is the approved local install, the process belongs to the signed-in user, and `/api/tags` contains the pinned `gemma3:1b` digest. It reuses a verified existing service. If no listener exists and the installed executable is present, it starts `ollama serve` with `OLLAMA_NO_CLOUD=1` and the fixed loopback host. It never pulls or downloads a model. Missing Ollama or model leaves safe document reading available with understandable guidance; an unverified process or unsafe binding blocks startup. The backend independently checks model identity before inference.

Exit is explicit through the tray menu or Exit shortcut. The controller sends `stop` on its private standard-input pipe so Uvicorn can close operations and storage through its lifespan. It can force-stop only its recorded backend child after checking the Windows venv parent-child relationship. It stops Ollama only when this launch created it. Closing a browser tab does not stop the service.

## Verification

| Check | Actual result |
| --- | --- |
| Launcher decisions | 12/12 PowerShell checks passed: installed/missing files, missing Ollama, missing model, pinned/wrong digest, verified reuse, unsafe binding, foreign process and same-user ownership. Missing executable/model and startup-file failures were simulated without modifying the installed model or build. |
| Production asset boundary | Targeted backend test passed: root and hashed JS served on the exact origin with no-store and CSP; wrong Host and cross-site asset request rejected; API remained protected. |
| Normal start | Actual installed Ollama executable and production backend started under the standard user. Both listeners were `127.0.0.1` only; `/api/v1/readiness` reached storage ready and inference ready with the pinned model digest. No model download occurred. |
| Repeated launch | A second launch reused the existing app and did not create a second backend. |
| Occupied port and recovery | A synthetic listener on port 8000 caused a clear refusal with exit code 1; that listener remained alive. After releasing it, the launcher reached ready mode. |
| Safe reuse and exit | With a separately started verified Ollama instance, Learnora launched and exited while leaving that Ollama listener running. A launch-owned Ollama and backend both closed after explicit exit. |
| Installed shortcuts | The Start shortcut reached ready mode; the Exit shortcut closed the app listener. Quoted script arguments and a local installed executable path containing a space were exercised. |
| Packaged Chrome | Chrome loaded the production origin with 7 local requests including built assets and 2 API responses, zero browser storage entries, and no Vite server. |
| Resource sample | One ready idle sample: backend worker approximately 53.4 MiB working set; Ollama service approximately 50.6 MiB. This excludes model-loaded inference peaks and is not a performance gate. |
| Full regression | Backend: 109 run in 67.032 s, 108 passed and one existing live Ollama skip. Frontend: four targeted checks passed and the pinned production build passed. The M8/M9 development-browser flows passed again against the updated backend; M10 packaged-browser check passed separately. |

The first live launch caught the Windows virtual environment redirector: its `python.exe` starts the base interpreter as a child, which owns port 8000. The launcher now verifies that relationship before accepting readiness or stopping the child. A second launch exposed the need to load the built-in .NET HTTP assembly in Windows PowerShell 5.1; the corrected probe passed. An early Ollama status could be transient while the installed service starts, so the launcher now waits for a verified model or an explicit missing-model response before reporting ready mode. Failed diagnostic attempts were contained to owned synthetic processes and left no app listener.

## Limits and review gate

The missing Ollama, missing model and missing build/Python paths were checked through deterministic decision tests; the installed binary, model and build were not removed. Full first-login timing, GPU peaks, DNS and process-scoped file/network tracing remain for M11. The packaged Chrome check establishes same-origin browser behavior, not privacy certification. The M7 accuracy and context-accounting limitations, M9 live AI integration gap, native Narrator and Windows Contrast theme checks, independent scoring, browser cache/crash inspection and unregistered sync review remain open. Use synthetic documents only until explicit privacy acceptance.

M10 is submitted for conditional synthetic-data development review. No M11 work has started and this record does not grant approval.
