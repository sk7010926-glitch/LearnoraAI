# Learnora AI V1 user guide — synthetic use only

Learnora AI is in final review. **Use synthetic documents only.** Privacy checks are pending, and AI-selected passages can be incomplete or wrong.

## Start and stop

Use the **Learnora AI** Desktop shortcut. Wait for the local application to open in your default browser at `http://127.0.0.1:8000/`. The local Ollama model must already be installed; Learnora does not download it. A second click returns to the running application. Use **Exit Learnora AI** or the tray Exit command to stop the application. Closing a browser tab leaves the local service running.

If startup reports a missing model or Ollama, install or start the approved local `gemma3:1b` model through the existing setup procedure, then retry. Reading may still be available when inference is unavailable. If port 8000 is occupied, close the conflicting application or seek help; Learnora will not terminate it. If storage is blocked, check that `%LOCALAPPDATA%\LearnoraAI` is local, unsynced and restricted to your Windows account. Do not bypass the warning.

## Study a document

1. Choose **Import document** and select a text-based PDF or UTF-8 TXT. The limit is 5 MiB and 30,000 extracted characters. Scanned-only, encrypted and unsupported files are rejected. The original file remains in its chosen location.
2. Open the document from the **Library**. Use **Previous** and **Next** to move through pages or paragraphs. An unreadable PDF page is flagged and omitted from study.
3. Choose **Summary** and **Generate summary**, or **Ask**, enter a question and choose **Ask document** (Ctrl+Enter also submits). Wait for processing, or choose **Cancel processing** while offered. An uncertain answer means Learnora could not establish a claim from reviewed passages.
4. Select a **View page/paragraph** citation to focus the cited passage in the reader. Choose **Return to point** to return to the study result. Open **Coverage details** to see reviewed and omitted ranges. Verify important claims against the document, especially on long or conflicting material.
5. Choose **Delete document**, then confirm **Delete from Learnora**. Cancel leaves it in the library. Deletion removes Learnora's logical record and managed copies, not your original file; forensic erasure is not guaranteed.

If an upload is interrupted, refresh the library before retrying to avoid duplicates. If a study request fails, verify local services and retry. If deletion is interrupted, restart Learnora and refresh the library so cleanup can resume. Avoid entering private documents until the final privacy gate is approved.

Keyboard users can Tab through controls, use arrow keys within the Reader/Summary/Ask tabs, and use Escape to close dialogs. Native Narrator and Windows Contrast acceptance remains pending; see `release-checklist.md`.
