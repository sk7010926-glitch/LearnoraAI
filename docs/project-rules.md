# Project rules

## File placement

| Location | Purpose |
| --- | --- |
| frontend/ | React and Vite source, public assets, UI tests and frontend configuration |
| backend/ | FastAPI, SQLite schema and migrations, local Ollama integration for Gemma 3 1B, backend tests and configuration |
| docs/ | Project rules, design notes and user guides |
| scripts/ | Reusable Windows-compatible automation and verification |
| Repository root | AGENTS.md and necessary repository-wide configuration only |

Choose the owning folder before writing. Keep generated output in its component's ignored build or cache directory. Reuse existing paths and check names case-insensitively. Avoid parallel trees, copied variants and backup files. Ask before deleting existing user work.

## Privacy and offline operation

- Keep software and AI usage at zero monetary cost. Use only free local tools and models with compatible licenses. No paid APIs, subscriptions, credits or cloud inference.

- Keep the workspace and runtime data outside cloud sync. Recheck registered sync roots and junctions after moving either location.
- Store private documents, extracted text, indexes, SQLite files and sidecars under %LOCALAPPDATA%\LearnoraAI outside the workspace. Verify the location is local and access is restricted to the intended user before storing data.
- Use local inference and loopback services only. Disable telemetry and cloud fallback. If a model is unavailable, stop and report it.
- Never commit private content, secrets or runtime data. Keep them out of frontend assets, logs, screenshots and diagnostics. Use synthetic fixtures. Git ignores are a secondary safeguard and do not protect tracked files.

## Working practices

- Use Windows-safe names, path APIs and quoted PowerShell paths. Avoid assumptions about drive letters, shell utilities or case-sensitive filenames.
- Inspect only relevant paths, combine related checks and reuse results. Keep output short. Expand the search when evidence is incomplete.
- Before handoff, review changed paths and content, check exclusions using dummy names and run relevant available tests. Report failures and skipped checks.
