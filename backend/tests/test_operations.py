"""Synthetic-only coordinator tests and live loopback requests. No HTTP test dependency."""
import io
import json
import socket
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from unittest.mock import patch
from uuid import UUID, uuid4

from backend.app import main
from backend.app.operations import CAPACITY, MAX_RESULT, TTL, Operations
from backend.app.session import HOST, JSON_LIMIT, PREFIX, Fault, Session
from backend.app.storage import guard, repository


def wait_until(predicate, timeout=5):
    end = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= end:
            raise AssertionError("test synchronization timed out")
        time.sleep(.01)


def wait_job(ops):
    ops._thread.join(5)
    if ops._thread.is_alive():
        raise AssertionError("task did not stop")


@contextmanager
def live():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
        server = main.server(port)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            wait_until(lambda: server.started)
            state = server.config.app.state
            wait_until(lambda: state.storage != "checking")
            yield port, state
        finally:
            server.should_exit = True
            thread.join(5)
            if thread.is_alive():
                raise AssertionError("server did not stop")


def request(port, path, token=None, method="GET", headers=None, body=None, duplicate=None):
    conn = HTTPConnection(HOST, port, timeout=5)
    values = {"Origin": f"http://{HOST}:{port}", "Sec-Fetch-Site": "same-origin"}
    if token is not None:
        values["Authorization"] = "Bearer " + token
    if path == "/session":
        values["X-Learnora-Bootstrap"] = "1"
    values.update(headers or {})
    try:
        conn.putrequest(method, PREFIX + path, skip_host="Host" in values)
        for key, value in values.items():
            if value is not None:
                conn.putheader(key, value)
        if duplicate:
            conn.putheader(*duplicate)
        if body:
            conn.putheader("Content-Length",str(len(body)))
        conn.endheaders(body)
        response = conn.getresponse()
        data = json.loads(response.read())
        if (response.getheader("Cache-Control") != "no-store"
                or response.getheader("Referrer-Policy") != "no-referrer"
                or response.getheader("Access-Control-Allow-Origin") is not None):
            raise AssertionError("unexpected response policy")
        if response.status >= 400:
            if set(data) != {"error"} or set(data["error"]) != {
                    "code","message","retryable","requestId"}:
                raise AssertionError("unexpected error shape")
            UUID(data["error"]["requestId"])
        return response.status, data
    finally:
        conn.close()


def bootstrap(port):
    code, payload = request(port,"/session",method="POST")
    if code != 200:
        raise AssertionError("bootstrap failed")
    return payload


class LocalServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = cls.enterClassContext(guard.checked_root())
        cls.root_path = root
        name = "m2-" + uuid4().hex + ".sqlite3"
        paths = [root/(name+suffix) for suffix in ("","-journal","-wal","-shm")]
        if any(guard._exists(p) for p in paths):
            raise AssertionError("unexpected fixture collision")

        def cleanup():
            for p in reversed(paths):
                if guard._exists(p):
                    if p.is_symlink() or p.is_junction():
                        raise AssertionError("unsafe test artifact")
                    p.unlink()

        cls.addClassCleanup(cleanup)
        cls.enterClassContext(patch.object(repository,"_NAME",name))
        cls.port, cls.state = cls.enterClassContext(live())
        cls.token = bootstrap(cls.port)["token"]


class LiveTests(LocalServerCase):
    def test_loopback_and_approved_routes(self):
        config = main.server(self.port).config
        self.assertEqual(config.host,"127.0.0.1")
        self.assertFalse(config.proxy_headers or config.access_log)
        expected = {"GET /readiness", "POST /session", "GET /operations/{opId}",
                    "POST /operations/{opId}/cancel", "GET /documents", "POST /documents",
                    "GET /documents/{id}", "DELETE /documents/{id}",
                    "POST /documents/{id}/summaries", "POST /documents/{id}/questions"}
        self.assertEqual({method.upper()+" "+path.removeprefix(PREFIX)
                          for path, methods in config.app.openapi()["paths"].items()
                          for method in methods},expected)
        with patch.object(main.ollama, "check_readiness", return_value=False):
            code, result = request(self.port,"/readiness",self.token)
        self.assertEqual((code,result["mode"],result["storage"],result["inference"]),
                         (200,"limited","ready","unavailable"))
        for path in ("/documents/unknown/summaries","/session/","/operations/unknown"):
            self.assertEqual(request(self.port,path,self.token)[0],404)

    def test_bootstrap_and_expired_launch(self):
        first = bootstrap(self.port)
        self.assertTrue(first == bootstrap(self.port))
        self.assertEqual(len(first["token"]),43)
        with patch.object(repository,"startup",side_effect=guard.StorageDenied("test")):
            with live() as (port,state):
                second = bootstrap(port)
                self.assertNotEqual(first["launchId"],second["launchId"])
                self.assertFalse(first["token"] == second["token"])
                self.assertEqual(request(port,"/readiness",self.token)[0],401)
                self.assertEqual(request(port,"/readiness",second["token"])[1]["mode"],"blocked")
                self.assertEqual(request(port,"/operations/test",second["token"])[0],503)
                with self.assertRaisesRegex(Fault,"storage_blocked"):
                    state.ops.submit("import",lambda work: {})
        with self.assertRaises(Fault):
            state.session.bootstrap()

    def test_exact_browser_boundary(self):
        for headers in ({"Origin":None},{"Origin":"null"},{"Origin":"http://localhost:8000"},
                        {"Origin":"http://127.0.0.1:5173"},
                        {"Origin":f"http://{HOST}:{self.port}.invalid"},
                        {"Host":f"localhost:{self.port}"},{"Sec-Fetch-Site":None},
                        {"Sec-Fetch-Site":"cross-site"},{"X-Learnora-Bootstrap":None},
                        {"X-Learnora-Bootstrap":"0"},{"Forwarded":"for=example.invalid"},
                        {"X-Forwarded-Host":"example.invalid"}):
            self.assertEqual(request(self.port,"/session",method="POST",headers=headers)[0],403)
        self.assertEqual(request(self.port,"/session",method="OPTIONS")[0],403)
        self.assertEqual(request(self.port,"/session",method="POST",
                                 duplicate=("Origin","null"))[0],403)
        self.assertEqual(request(self.port,"/readiness",self.token,
                                 duplicate=("Authorization","Bearer invalid"))[0],403)

    def test_missing_or_wrong_credentials(self):
        for path,method in (("/readiness","GET"),("/operations/test","GET"),
                            ("/operations/test/cancel","POST")):
            for bad in (None,"wrong"):
                self.assertEqual(request(self.port,path,bad,method)[0],401)
        for hdr,status in (({"Origin":None},200),({"Sec-Fetch-Site":None},200),
                           ({"Origin":None,"Sec-Fetch-Site":None},403),
                           ({"Origin":"null"},403),({"Sec-Fetch-Site":"cross-site"},403)):
            self.assertEqual(request(self.port,"/readiness",self.token,headers=hdr)[0],status)
        self.assertEqual(request(self.port,"/operations/test/cancel",self.token,"POST",
                                 {"Origin":None})[0],403)

    def test_remote_peer_refused(self):
        session = Session(self.port)
        with self.assertRaisesRegex(Fault,"forbidden"):
            session.authorize({"client":("192.0.2.1",100),"server":(HOST,self.port)})

    def test_transport_and_redaction(self):
        marker = "synthetic-private-name"
        output = io.StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            for body,expected in ((marker.encode(),400),(b"x"*JSON_LIMIT,400),
                                  (b"x"*(JSON_LIMIT+1),413)):
                code, response = request(self.port,"/session",method="POST",body=body)
                self.assertEqual(code,expected)
                self.assertNotIn(marker,str(response))
            self.assertEqual(request(self.port,"/readiness?secret="+marker,self.token)[0],400)
            with patch.object(self.state.ops,"status",side_effect=RuntimeError(marker)):
                code, response = request(self.port,"/operations/"+marker,self.token)
                self.assertEqual(code,500)
                self.assertNotIn(marker,str(response))
        self.assertFalse(marker in output.getvalue() or self.token in output.getvalue())

    def test_live_status_concurrency_and_cancel(self):
        started, release = threading.Event(), threading.Event()

        def task(work):
            work.progress("extracting",1,3)
            started.set()
            release.wait(5)
            return {"late":"discard"}

        key = self.state.ops.submit("import",task)
        path = "/operations/"+key
        try:
            self.assertTrue(started.wait(2))
            with ThreadPoolExecutor(max_workers=3) as pool:
                responses = list(pool.map(lambda _:request(self.port,path,self.token),range(3)))
            for code,data in responses:
                self.assertEqual((code,data["state"],data["completed"],data["total"]),
                                 (200,"running",1,3))
            for _ in range(2):
                code,data = request(self.port,path+"/cancel",self.token,"POST")
                self.assertEqual((code,data["state"]),(202,"cancelling"))
        finally:
            release.set()
            wait_job(self.state.ops)
        code,data = request(self.port,path+"/cancel",self.token,"POST")
        self.assertEqual((code,data["state"]),(200,"cancelled"))
        self.assertNotIn("result",data)

    def test_idle_expiry_and_unsafe_storage(self):
        with live() as (port,state):
            token = bootstrap(port)["token"]
            with patch("backend.app.operations.TTL",0.05):
                key = state.ops.submit("import",lambda w: {"synthetic":True})
                wait_job(state.ops)
                wait_until(lambda: key not in state.ops._jobs)
                self.assertEqual(request(port,"/operations/"+key,token)[0],404)
            key = state.ops.submit("import",lambda w: {"synthetic":True})
            wait_job(state.ops)
            self.assertEqual(request(port,"/operations/"+key+"/cancel",token,"POST")[0],409)
            with patch.object(guard,"_sync_roots",return_value=None):
                self.assertEqual(request(port,"/operations/"+key,token)[0],503)
            self.assertEqual(request(port,"/readiness",token)[1]["storage"],"blocked")
            self.assertFalse(state.ops._jobs)

    def test_import_identity_rechecked_before_return(self):
        # Seed only the disposable M2 fixture. No document routes are involved.
        doc = repository.insert("fixture.txt", "txt", "test", [repository.Unit(1,0,4)])
        def committed(work):
            if work.begin_commit():
                return {"document": {"id":doc.id, "version":doc.version}}
        key = self.state.ops.submit("import",committed)
        wait_job(self.state.ops)
        path = "/operations/"+key
        code, data = request(self.port,path,self.token)
        self.assertEqual((code,data["state"],data["documentId"]),(200,"succeeded",doc.id))
        repository.begin_delete(doc.id,doc.version)
        self.assertEqual(request(self.port,path,self.token)[0],404)
        repository.finish_delete(doc.id)


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.version = 1
        self.ops = Operations(str(uuid4()),clock=lambda:self.now,
                              current=lambda doc,version:version==self.version)
        self.ops.storage(True)
        self.addCleanup(self.ops.close)

    def test_slot_and_cancel_before_barrier(self):
        ready, release = threading.Event(), threading.Event()
        commits = []

        def task(work):
            ready.set()
            release.wait(5)
            if work.begin_commit():
                commits.append(1)
            return {"discard":True}

        def compete(_):
            try:
                return self.ops.submit("import",task)
            except Fault as fault:
                return fault.code

        try:
            with ThreadPoolExecutor(max_workers=6) as pool:
                keys = list(pool.map(compete,range(6)))
            self.assertEqual(keys.count("busy"),5)
            key = next(k for k in keys if k!="busy")
            self.assertTrue(ready.wait(2))
            self.ops.cancel(key)
            with self.assertRaisesRegex(Fault,"busy"):
                self.ops.submit("import",task)
        finally:
            release.set()
            wait_job(self.ops)
        self.assertFalse(commits)
        self.assertEqual(self.ops.status(key)["state"],"cancelled")
        self.assertNotIn("result",self.ops.status(key))

    def test_barrier_first(self):
        ready, release = threading.Event(), threading.Event()

        def task(work):
            if work.begin_commit():
                ready.set()
            release.wait(5)
            return {"ok":True}

        key = self.ops.submit("import",task)
        try:
            self.assertTrue(ready.wait(2))
            self.assertFalse(self.ops.status(key)["cancellable"])
            with self.assertRaisesRegex(Fault,"not_cancellable"):
                self.ops.cancel(key)
        finally:
            release.set()
            wait_job(self.ops)
        self.assertEqual(self.ops.status(key)["result"],{"ok":True})

    def test_queued_cancel_before_task_entry(self):
        release, entered = threading.Event(), threading.Event()
        run = self.ops._run

        def delayed(job, task):
            release.wait(5)
            run(job,task)

        with patch.object(self.ops,"_run",side_effect=delayed):
            key = self.ops.submit("import",lambda work: entered.set())
            try:
                self.assertEqual(self.ops.status(key)["state"],"queued")
                self.ops.cancel(key)
            finally:
                release.set()
                wait_job(self.ops)
        self.assertFalse(entered.is_set())
        self.assertEqual(self.ops.status(key)["state"],"cancelled")

    def test_cleanup_error_after_cancellation(self):
        started = threading.Event()

        def task(work):
            started.set()
            work.cancel.wait(5)
            raise OSError("synthetic-private-marker")

        key = self.ops.submit("import",task)
        self.assertTrue(started.wait(2))
        self.ops.cancel(key)
        wait_job(self.ops)
        job = self.ops.status(key)
        self.assertEqual(job["state"],"failed")
        self.assertEqual(job["error"]["code"],"operation_failed")
        self.assertNotIn("synthetic-private-marker",str(job))
        self.assertNotIn("result",job)

    def test_stale_before_and_after_completion(self):
        doc = str(uuid4())
        for invalidate in ("version","active","completed","before_publish"):
            self.version = 1
            ready, release = threading.Event(), threading.Event()

            def task(work):
                ready.set()
                release.wait(5)
                return {"late":"discard"}

            key = self.ops.submit("summary",task,document_id=doc,version=1)
            try:
                self.assertTrue(ready.wait(2))
                if invalidate=="active":
                    self.ops.invalidate(doc)
                if invalidate=="before_publish":
                    self.version = 2
            finally:
                release.set()
                wait_job(self.ops)
            if invalidate=="completed":
                self.ops.invalidate(doc)
            if invalidate=="version":
                self.version = 2
            with self.assertRaisesRegex(Fault,"missing"):
                self.ops.status(key)

    def test_expiry_and_capacity(self):
        keys = []
        for _ in range(CAPACITY):
            keys.append(self.ops.submit("import",lambda w: {"done":True}))
            wait_job(self.ops)
        self.now = TTL-0.01
        with self.assertRaisesRegex(Fault,"busy"):
            self.ops.submit("import",lambda w:{})
        self.assertEqual(self.ops.status(keys[0])["state"],"succeeded")
        next_key = self.ops.submit("import",lambda w: {"done":True})
        wait_job(self.ops)
        with self.assertRaisesRegex(Fault,"missing"):
            self.ops.status(keys[0])
        self.assertEqual(self.ops.status(next_key)["state"],"succeeded")
        self.assertEqual(len(self.ops._jobs), CAPACITY)
        self.now = TTL
        with self.assertRaisesRegex(Fault,"missing"):
            self.ops.status(keys[1])
        self.assertEqual(list(self.ops._jobs), [next_key])

    def test_failure_cleanup_and_result_cap(self):
        def fail(work):
            raise RuntimeError("sensitive-synthetic-data")

        for task in (fail,lambda w: {"oversized":"X"*MAX_RESULT}):
            key = self.ops.submit("import",task)
            wait_job(self.ops)
            status = self.ops.status(key)
            self.assertEqual(status["state"],"failed")
            self.assertNotIn("result",status)
            self.assertNotIn("sensitive-synthetic-data",str(status))

    def test_shutdown_drops_results_and_stops_work(self):
        started = threading.Event()

        def task(work):
            started.set()
            work.cancel.wait(5)
            return {"late":True}

        self.ops.submit("import",task)
        self.assertTrue(started.wait(2))
        self.ops.close()
        self.assertFalse(self.ops._thread.is_alive())
        self.assertFalse(self.ops._jobs)
        with self.assertRaisesRegex(Fault,"storage_blocked"):
            self.ops.submit("import",task)
