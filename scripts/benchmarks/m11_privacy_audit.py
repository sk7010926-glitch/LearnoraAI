"""Standard-user process-attributed privacy, offline loopback, and marker audit."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.app import main
from backend.app.inference import ollama
from backend.app.storage import guard, repository
from fixtures import pdf
from m11_evaluate import Api

MARKER_PDF = "LEARNORA_AUDIT_PDF_7149"
MARKER_TXT = "LEARNORA_AUDIT_TXT_8253"
SYNC_PROCESS_HINTS = ("onedrive", "dropbox", "googledrive", "icloud", "box", "nextcloud", "syncthing", "resilio")


def _find_chrome():
    for candidate in (
        Path(os.environ.get("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    ):
        if candidate.is_file():
            return candidate
    return None


def _scan_tree_for_markers(root_dir, markers, *, since_epoch=None):
    hits = []
    if not root_dir.exists():
        return hits
    for path in root_dir.rglob("*"):
        if not path.is_file():
            continue
        if since_epoch is not None:
            try:
                if path.stat().st_mtime < since_epoch:
                    continue
            except OSError:
                continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        for m in markers:
            if m.encode("utf-8") in raw or m.encode("utf-16-le") in raw:
                hits.append((str(path), m))
    return hits


def main_audit():
    if not ollama.check_readiness():
        raise RuntimeError("Local Ollama gemma3:1b is required for live privacy audit")

    events = {
        "network_connects": [],
        "dns_lookups": [],
        "non_loopback": [],
        "writes_outside_private_root": [],
        "subprocesses": [],
    }
    private_root = (Path(os.environ["LOCALAPPDATA"]) / "LearnoraAI").resolve()
    audit_active = {"on": True}
    audit_lock = threading.Lock()

    def audit_hook(event, args):
        if not audit_active["on"]:
            return
        with audit_lock:
            if event == "socket.connect" and len(args) >= 2:
                addr = args[1]
                host = addr[0] if isinstance(addr, tuple) and addr else str(addr)
                events["network_connects"].append(host)
                if host not in ("127.0.0.1", "::1"):
                    events["non_loopback"].append(("connect", host))
            elif event == "socket.getaddrinfo" and args:
                host = str(args[0])
                events["dns_lookups"].append(host)
                if host not in ("127.0.0.1", "::1", "localhost", "None", ""):
                    events["non_loopback"].append(("getaddrinfo", host))
            elif event == "open" and len(args) >= 2:
                path_arg, mode = args[0], str(args[1] or "")
                if isinstance(path_arg, (str, bytes, os.PathLike)) and any(ch in mode for ch in ("w", "a", "x", "+")):
                    raw_path = os.fsdecode(path_arg)
                    if raw_path.lower().startswith("\\\\.\\"):
                        return
                    try:
                        resolved = Path(os.path.abspath(raw_path))
                        if resolved != private_root and private_root not in resolved.parents:
                            events["writes_outside_private_root"].append((event, str(resolved)))
                    except OSError:
                        pass
            elif event in ("os.mkdir", "os.rename", "os.replace", "os.unlink", "tempfile.mkstemp") and args:
                for item in args[:2]:
                    if isinstance(item, (str, bytes, os.PathLike)):
                        try:
                            resolved = Path(os.path.abspath(os.fsdecode(item)))
                            if resolved != private_root and private_root not in resolved.parents:
                                events["writes_outside_private_root"].append((event, str(resolved)))
                        except OSError:
                            pass
            elif event == "subprocess.Popen" and args:
                events["subprocesses"].append(str(args[0]))

    sys.addaudithook(audit_hook)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    srv = main.server(port, serve_frontend=True)
    thread = threading.Thread(target=srv.run, daemon=True)
    started_at = time.time() - 1.0
    thread.start()
    try:
        end = time.monotonic() + 10.0
        while not srv.started and time.monotonic() < end:
            time.sleep(0.05)
        state = srv.config.app.state
        while state.storage == "checking" and time.monotonic() < end:
            time.sleep(0.05)

        class PortApi(Api):
            def __init__(self, p):
                self.port = p
                self.token = None
                st, data, _ = self.call("POST", "/session", body=b"", bootstrap=True)
                if st != 200:
                    raise RuntimeError("session failed")
                self.token = data["token"]

            def call(self, method, route, *, body=None, headers=None, bootstrap=False):
                import http.client
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
                vals = {"Origin": f"http://127.0.0.1:{self.port}", "Sec-Fetch-Site": "same-origin", **(headers or {})}
                if self.token:
                    vals["Authorization"] = "Bearer " + self.token
                if bootstrap:
                    vals["X-Learnora-Bootstrap"] = "1"
                try:
                    conn.request(method, "/api/v1" + route, body=body, headers=vals)
                    resp = conn.getresponse()
                    raw = resp.read()
                    return resp.status, json.loads(raw), resp.getheader("ETag")
                finally:
                    conn.close()

        api = PortApi(port)
        pdf_bytes = pdf([
            f"The Solstice seminar meets on Friday in Cedar Hall. Marker {MARKER_PDF}.",
            "The tutor is Mira Vale. She brings six maps.",
        ])
        txt_bytes = (
            f"The Horizon workshop meets on Tuesday in Elm Hall. Marker {MARKER_TXT}.\n\n"
            "The tutor is Ben Park. He brings nine lenses."
        ).encode("utf-8")

        owned = []
        try:
            doc_pdf = api.upload("audit-lumen.pdf", pdf_bytes)
            owned.append(doc_pdf)
            doc_txt = api.upload("audit-orion.txt", txt_bytes)
            owned.append(doc_txt)
            r_pdf, etag_pdf = api.reader(doc_pdf)
            r_txt, etag_txt = api.reader(doc_txt)
            assert MARKER_PDF in r_pdf["text"] and MARKER_TXT in r_txt["text"]

            _, sum_res, sum_err = api.study(doc_pdf, etag_pdf, None)
            assert not sum_err and sum_res["outcome"] == "supported", (sum_err, sum_res)
            _, qa_res, qa_err = api.study(doc_txt, etag_txt, "Which day is the workshop?")
            assert not qa_err and qa_res["outcome"] == "supported", (qa_err, qa_res)

            # Missing-model simulation without altering installed model
            with patch.object(ollama, "check_readiness", return_value=False):
                st_r, read_data, _ = api.call("GET", "/readiness")
                assert st_r == 200 and read_data["inference"] == "unavailable"
                st_q, err_q, _ = api.call("POST", f"/documents/{doc_txt['id']}/questions",
                                          body=json.dumps({"question": MARKER_TXT}).encode(),
                                          headers={"If-Match": etag_txt, "Content-Type": "application/json"})
                assert st_q == 503 and MARKER_TXT not in json.dumps(err_q)

            # Cancel a study job
            st_c, op_c, _ = api.call("POST", f"/documents/{doc_pdf['id']}/summaries", body=b"", headers={"If-Match": etag_pdf})
            assert st_c == 202
            api.call("POST", f"/operations/{op_c['id']}/cancel", body=b"")
            api.job(op_c)

            # Chrome offline-DNS isolated check (temporary profile outside workspace, cleaned immediately)
            chrome_hits = []
            chrome_external = []
            chrome = _find_chrome()
            audit_active["on"] = False
            if chrome is not None:
                tmp_dir = Path(tempfile.mkdtemp(prefix="learnora-chrome-audit-"))
                netlog = tmp_dir / "netlog.json"
                try:
                    subprocess.run(
                        [
                            str(chrome),
                            "--headless=new",
                            "--disable-gpu",
                            "--no-first-run",
                            "--no-default-browser-check",
                            "--disable-background-networking",
                            "--no-pings",
                            "--disable-component-update",
                            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                            f"--user-data-dir={tmp_dir / 'profile'}",
                            f"--log-net-log={netlog}",
                            "--dump-dom",
                            f"http://127.0.0.1:{port}/",
                        ],
                        capture_output=True,
                        timeout=20,
                        check=False,
                    )
                    chrome_hits = _scan_tree_for_markers(tmp_dir / "profile", (MARKER_PDF, MARKER_TXT))
                    if netlog.exists():
                        import re
                        nl_text = netlog.read_text(encoding="utf-8", errors="ignore")
                        for url in re.findall(r'"url"\s*:\s*"([^"]+)"', nl_text):
                            if not url.startswith((f"http://127.0.0.1:{port}", "data:", "blob:", "chrome:")):
                                chrome_external.append(url[:120])
                finally:
                    shutil.rmtree(tmp_dir, ignore_errors=True)
            audit_active["on"] = True
        finally:
            for d in repository.list_documents():
                if d.display_name in ("audit-lumen.pdf", "audit-orion.txt"):
                    try:
                        _, et = api.reader({"id": d.id, "version": d.version})
                        api.delete({"id": d.id, "version": d.version}, et)
                    except Exception:
                        pass
    finally:
        srv.should_exit = True
        thread.join(5)
        audit_active["on"] = False

    # Post-delete and post-shutdown marker scans
    import sqlite3
    with sqlite3.connect(private_root / "learnora.sqlite3") as db:
        remaining_audit_rows = db.execute(
            "SELECT count(*) FROM document WHERE display_name IN ('audit-lumen.pdf', 'audit-orion.txt')"
        ).fetchone()[0]
    private_hits = _scan_tree_for_markers(private_root, (MARKER_PDF, MARKER_TXT))
    temp_hits = _scan_tree_for_markers(Path(tempfile.gettempdir()), (MARKER_PDF, MARKER_TXT), since_epoch=started_at)
    sidecars = [str(p.name) for p in private_root.rglob("*") if p.suffix in (".sqlite3-journal", ".sqlite3-wal", ".sqlite3-shm")]
    tmp_leftovers = [str(p.name) for p in (private_root / "tmp").glob("*")] if (private_root / "tmp").exists() else []

    # Check running processes for unregistered sync tools
    ps_out = subprocess.check_output(["tasklist", "/FO", "CSV", "/NH"], text=True, errors="ignore")
    sync_procs = [line.split(",")[0].strip('"') for line in ps_out.splitlines()
                  if any(h in line.lower() for h in SYNC_PROCESS_HINTS)]

    report = {
        "backend_non_loopback": events["non_loopback"],
        "backend_connect_count": len(events["network_connects"]),
        "backend_dns_lookups": sorted(set(events["dns_lookups"])),
        "backend_writes_outside_private_root": events["writes_outside_private_root"],
        "chrome_tested": chrome is not None,
        "chrome_profile_marker_hits": chrome_hits,
        "chrome_external_urls": sorted(set(chrome_external)),
        "logical_audit_rows_remaining": remaining_audit_rows,
        "sqlite_freelist_raw_marker_hits": private_hits,
        "system_temp_marker_hits": temp_hits,
        "sqlite_sidecars_remaining": sidecars,
        "private_tmp_remaining": tmp_leftovers,
        "detected_sync_processes": sorted(set(sync_procs)),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main_audit()
