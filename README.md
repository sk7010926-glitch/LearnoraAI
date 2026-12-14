# Learnora AI

Privacy-preserving, offline-first V1 academic study assistant for a single Windows user. Learnora AI imports local text-based PDF and UTF-8 TXT documents, displays source-mapped pages and paragraphs, and generates extractive summaries and grounded answers using a local Gemma 3 1B model via Ollama with strict citation and uncertainty checks.

> **Project status — V1 review hold (synthetic data only):** Automated and synthetic live checks pass through Phase 5 M11, but **final release approval is blocked** pending (1) independent human grounding sign-off, (2) one native Windows Narrator and Contrast accessibility session, and (3) elevated process-scoped offline ETW/firewall verification. Do not enter private documents until release gates are approved.

## Features (V1)

- **Local document library & reader (`FR-01`–`FR-03`):** Import text-based PDF and UTF-8 TXT files up to `5 MiB` (`5,242,880` bytes) and `30,000` normalized Unicode code points. Preserves PDF page numbers (excluding and flagging unreadable blank pages) and TXT paragraph ordinals.
- **Extractive summaries & grounded Q&A (`FR-04`–`FR-06`):** Selects `1–5` verbatim cited extracts for summaries and directly supporting excerpts for nonblank questions using constrained JSON selection (`P1`–`P5` or `UNKNOWN`) plus deterministic validation for subject, relation, numerical units, negation, qualifiers, and cross-window contradictions. Discloses partial coverage when only part of a document is reviewed.
- **Safe deletion (`FR-07`):** Confirmed removal deletes logical SQLite records and managed copies while leaving the user's original file untouched (logical removal only; SQLite freelist bytes are not forensically erased).
- **Local privacy & resource bounds (`NFR-01`–`NFR-06`):** Loopback-only FastAPI and Ollama services (`127.0.0.1`), per-launch 256-bit bearer token, strict `Host`/`Origin`/`Sec-Fetch-Site` validation, guarded storage under `%LOCALAPPDATA%\LearnoraAI` (owner ACL, fixed-drive, reparse-point, and registered sync-root checks), single active heavy-operation slot with cancellation, and `4,096`-token context budgeting with a `512`-token output reserve.

## Architecture & technology stack

- **Frontend:** React `18.3.1`, Vite `7.3.8` (`frontend/dist/` served by FastAPI from `http://127.0.0.1:8000/` in production; zero external fonts, CDNs, or telemetry).
- **Backend:** Python `3.13.7`, FastAPI `0.168.0`, Uvicorn `0.56.0`, SQLite (`learnora.sqlite3`), `pypdf 7.3.1`, `python-multipart 0.0.34`.
- **Local AI inference:** Ollama `0.40.22` (`OLLAMA_NO_CLOUD=1`, `OLLAMA_HOST=127.0.0.1:11434`) running pinned **`gemma3:1b`** Q4_K_M (digest `97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c`, `num_ctx=4096`, `num_predict=512`, `temperature=0`, `seed=42`). No additional AI agents, vector databases, model downloads, or cloud APIs.
- **Launcher:** Windows PowerShell 5.1 controller (`scripts/start-learnora.ps1`, `scripts/stop-learnora.ps1`) with single-instance mutex and explicit tray/shortcut exit.

See [docs/system-architecture.md](docs/system-architecture.md), [docs/api-design.md](docs/api-design.md), and [docs/database-design.md](docs/database-design.md) for detailed designs.

## Installation & setup (Windows)

Prerequisites: Windows 10/11, Python 3.13+, Node.js (for building frontend assets), and Ollama `0.40.22` installed under `%LOCALAPPDATA%\Programs\Ollama` with `OLLAMA_NO_CLOUD=1` and `OLLAMA_HOST=127.0.0.1:11434` (see [docs/environment-setup.md](docs/environment-setup.md)).

1. **Backend environment:**
   ```powershell
   python -m venv backend/.venv
   backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
   ```
2. **Frontend production build:**
   ```powershell
   Push-Location frontend
   npm ci
   npm run build
   Pop-Location
   ```
3. **Local model (pinned V1 baseline):**
   ```powershell
   ollama pull gemma3:1b
   ```
   Verify the digest matches `97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c`. Learnora never auto-pulls models at runtime.
4. **Optional Desktop shortcuts (current user):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/install-learnora-shortcuts.ps1
   ```

## Startup & usage

- **Start the application:** Double-click the **Learnora AI** Desktop shortcut, or run:
  ```powershell
  powershell -NoProfile -STA -ExecutionPolicy Bypass -File scripts/start-learnora.ps1
  ```
  For headless/CLI launch without tray icon or auto-opening the browser, pass `-NoBrowser -NoTray`. The app serves on `http://127.0.0.1:8000/`.
- **Stop the application:** Use **Exit Learnora AI** on the Desktop, the tray **Exit Learnora AI** item, or:
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts/stop-learnora.ps1
  ```
- **Workflow:** Import a synthetic PDF or TXT file -> open it in **Reader** -> run **Summary** or **Ask** -> inspect **View page/paragraph** citations and **Coverage details** -> confirm **Delete from Learnora** when finished. Full instructions are in [docs/user-guide.md](docs/user-guide.md).

## Folder structure

```text
LearnoraAI/
├── AGENTS.md
├── README.md
├── backend/
│   ├── app/
│   │   ├── documents/      # Bounded extraction worker (pypdf/TXT) and upload/reader routes
│   │   ├── inference/      # Loopback Ollama Gemma 3 1B adapter and token-budget checks
│   │   ├── storage/        # Windows ACL/sync guard, SQLite repository, v001 schema
│   │   ├── study/          # Lexical windowing, conservative validation, summary/Q&A routes
│   │   ├── main.py         # FastAPI app, middleware, readiness, static dist serving
│   │   ├── operations.py   # Single-slot job coordinator, cancellation, bounded history
│   │   └── session.py      # Host/origin/Fetch-Metadata/bearer boundary
│   ├── prompts/            # Evidence-selection system prompt
│   ├── requirements.txt    # Pinned Python dependencies
│   └── tests/              # M1–M7 & M10 synthetic unit/integration suites + synthetic fixtures
├── frontend/
│   ├── src/                # React client, Library/Reader UI, StudyWorkspace, CSS
│   ├── tests/              # Node unit tests and Playwright/CDP browser checks
│   ├── package.json
│   └── vite.config.js
├── scripts/
│   ├── benchmarks/         # Isolated SRS/holdout evaluators, resource probes, privacy audit
│   ├── start-learnora.ps1  # Single-instance launcher & tray controller
│   ├── stop-learnora.ps1   # Explicit stop signal
│   ├── install-learnora-shortcuts.ps1
│   ├── test-launcher.ps1   # 12 deterministic launcher policy checks
│   └── verify-offline-isolation.ps1  # Two-terminal elevated ETW/firewall audit script
└── docs/                   # SRS, design specs, M1–M11 reviews, user guide, release checklist
```

## Verification & testing results

Recorded on 14 December 2026 in [docs/m11-final-verification.md](docs/m11-final-verification.md):

| Check | Result | Command |
| --- | --- | --- |
| Backend M1–M11 suite | **111/111 passed** (`55.866 s`) | `backend/.venv/Scripts/python.exe -B -u -m unittest backend.tests.test_study backend.tests.test_evidence backend.tests.test_documents backend.tests.test_operations backend.tests.test_guard backend.tests.test_repository backend.tests.test_extract backend.tests.test_dev_origin backend.tests.test_production_assets` |
| Frontend unit tests | **4/4 passed** (`482.57 ms`) | `node --test frontend/tests/date.test.mjs frontend/tests/study.test.mjs` |
| Launcher checks | **12/12 passed** | `powershell -ExecutionPolicy Bypass -File scripts/test-launcher.ps1` |
| Live SRS & fresh evaluation | **10/10** & **5/5** on Frozen 1, Frozen 2, and Fresh Unseen (`16/16` valid citations, `0` false rejections) | [scripts/benchmarks/m11_evaluate.py](scripts/benchmarks/m11_evaluate.py) |
| Context accounting | Verified pre-flight byte bound (`<= 3,584` UTF-8 bytes) + live truncation & worst-case `2,959 <= 3,584` token check | `test_live_worst_case_budget_prevents_silent_truncation` in [backend/tests/test_study.py](backend/tests/test_study.py) |
| Standard-user privacy audit | `0` backend non-loopback calls (`76` connects to `127.0.0.1`), `0` out-of-root writes, `0` `%TEMP%`/Chrome-profile markers | `backend/.venv/Scripts/python.exe -B -u scripts/benchmarks/m11_privacy_audit.py` |

## Pending release gates & known limitations

**Release approval remains pending.** The following gates are explicitly **not** complete:
1. **Independent human grounding review (pending):** The worksheet in [docs/m11-human-review-instructions.md](docs/m11-human-review-instructions.md) and captured outputs in [docs/m11-human-review-evidence.json](docs/m11-human-review-evidence.json) reflect AI-assisted preparation only; independent human scoring and negative-control sign-off remain open.
2. **Native Windows accessibility (pending):** Native Windows Narrator and Windows Contrast theme verification must be completed once on the final candidate per [docs/release-checklist.md](docs/release-checklist.md).
3. **Full elevated offline & ETW verification (pending / blocked under standard user):** Kernel ETW (`logman`) and `pktmon` returned `Access is denied` under standard-user privileges. Run [scripts/verify-offline-isolation.ps1](scripts/verify-offline-isolation.ps1) in a two-terminal elevated + standard-user session when authorized.

**Known limitations:**
- V1 supports short, explicit English statements only; OCR, image-only scans, password-protected PDFs, and Office formats are unsupported.
- Conservative abstention can produce false rejections on unseen syntax outside supported patterns, and partial-document summaries cannot guarantee whole-document coverage above `32` windows.
- Deletion removes SQLite rows logically without guaranteeing forensic erasure of unallocated freelist bytes.

## Future roadmap (not started)

Planned increments defined in [docs/requirements.md](docs/requirements.md) after V1 approval:
- **V2 (Guided practice):** Cited multiple-choice practice quizzes (`FR-08`), weak-topic tracking below `60%` after at least `5` graded answers (`FR-09`), ordered revision recommendations (`FR-10`), and a local dashboard (`FR-11`).
- **V3 (Assignment tracking):** Local assignment CRUD with overdue flagging (`FR-12`), plus separately approved optional candidates such as local OCR and local reminders.
