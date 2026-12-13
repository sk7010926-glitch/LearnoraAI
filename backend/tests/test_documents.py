"""Real loopback requests against disposable synthetic stores only."""
import io
import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from unittest.mock import patch

from backend.app.documents import routes, worker
from backend.app.documents.extract import MAX_BYTES
from backend.app.session import HOST, MULTIPART_OVERHEAD, PREFIX
from backend.app.storage import guard, repository
from backend.tests.test_extract import exact_pdf, pdf
from backend.tests.test_operations import LocalServerCase, bootstrap, live, request, wait_until

BOUNDARY = b"Learnora-test-A4"
END = b"\r\n--" + BOUNDARY + b"--\r\n"
MIME = "multipart/form-data; boundary=" + BOUNDARY.decode()
CONFIRM = {"X-Confirm-Delete":"yes", "If-Match":'"1"'}


def packet(raw, name="notes.txt", field="file", mime="application/octet-stream", pad=0):
    return (b"--" + BOUNDARY + b'\r\nContent-Disposition: form-data; name="' +
            field.encode() + b'"; filename="' + name.encode() +
            b'"\r\nContent-Type: ' + mime.encode() + b" "*pad + b"\r\n\r\n" + raw + END)


class DocumentTests(LocalServerCase):
    def setUp(self):
        self.before = {doc.id for doc in repository.list_documents()}

    def tearDown(self):
        wait_until(lambda: self.state.ops._active is None)
        for doc in repository.list_documents():
            if doc.id not in self.before:
                self.state.ops.invalidate(doc.id)
                repository.begin_delete(doc.id,doc.version)
                repository.finish_delete(doc.id)

    def send(self, data, *, chunked=False, mime=MIME, token=True, port=None):
        port = port or self.port
        headers = {"Content-Type":mime,"Origin":f"http://{HOST}:{port}"}
        if token:
            headers["Authorization"] = "Bearer " + (self.token if token is True else token)
        with closing(HTTPConnection(HOST,port,timeout=15)) as conn:
            body = iter(data) if chunked else data
            conn.request("POST",PREFIX+"/documents",body,headers,encode_chunked=chunked)
            response = conn.getresponse()
            self.assertEqual(response.getheader("Cache-Control"),"no-store")
            return response.status,json.loads(response.read())

    def poll(self, key, port=None, token=None):
        deadline = time.monotonic()+23
        while time.monotonic()<deadline:
            code, op = request(port or self.port,"/operations/"+key,token or self.token)
            self.assertEqual(code,200)
            if op["state"] in ("failed","succeeded","cancelled"):
                return op
            time.sleep(.04)
        self.fail("operation timeout")

    def completed(self, body, **kwargs):
        code, job = self.send(body,**kwargs)
        self.assertEqual(code,202)
        result = self.poll(job["id"])
        self.assertEqual(result["state"],"succeeded",result.get("error",{}).get("code"))
        return result

    def get_reader(self, doc):
        with closing(HTTPConnection(HOST,self.port,timeout=5)) as conn:
            conn.request("GET",PREFIX+"/documents/"+doc,headers={
                "Authorization":"Bearer "+self.token,"Sec-Fetch-Site":"same-origin"})
            response = conn.getresponse()
            self.assertEqual(response.status,200)
            self.assertEqual(response.getheader("ETag"),'"1"')
            return json.loads(response.read())

    def remove(self, doc, headers=None):
        return request(self.port,"/documents/"+doc,self.token,"DELETE",
                       CONFIRM if headers is None else headers)

    def test_upload_roundtrip_duplicates_and_exact_sources(self):
        raw = "🌙A\r\n\r\nβ".encode()
        name = "Synthetic-🌙.txt"
        first = self.completed(packet(raw,name))
        second = self.completed(packet(b"other",name))
        a,b = [op["result"]["document"]["id"] for op in (first,second)]
        self.assertNotEqual(a,b)
        doc = self.get_reader(a)
        self.assertEqual(doc["text"],"🌙A\n\nβ")
        self.assertEqual(doc["document"]["displayName"],name)
        self.assertEqual(doc["units"][1],dict(ordinal=2,startCp=4,endCp=5,readable=True))
        self.assertEqual(self.get_reader(b)["text"],"other")
        code, listing = request(self.port,"/documents",self.token)
        self.assertEqual(code,200)
        self.assertEqual({d["id"] for d in listing["documents"]},{a,b})
        self.assertNotIn("text",listing["documents"][0])
        with live() as (port,state):
            code, reopened = request(port,"/documents/"+a,bootstrap(port)["token"])
            self.assertEqual((code,reopened),(200,doc))

    def test_mixed_pdf_warnings(self):
        raw = pdf("Alpha","","Omega")
        job = self.completed(packet(raw,"notes.pdf",mime="application/pdf"))
        doc = self.get_reader(job["result"]["document"]["id"])
        self.assertEqual(doc["text"],"AlphaOmega")
        self.assertEqual(doc["warnings"],[dict(code="unreadable_page",ordinal=2)])
        self.assertEqual(job["warnings"],doc["warnings"])
        self.assertEqual(doc["units"][2],dict(ordinal=3,startCp=5,endCp=10,readable=True))

    def test_chunked_without_length_and_split_boundaries(self):
        body = packet(b"one\r\n--Learnora-test-Z\r\ntwo")
        fragments = [body[i:i+3] for i in range(0,len(body),3)]
        job = self.completed(fragments,chunked=True)
        self.assertEqual(self.get_reader(job["result"]["document"]["id"])["text"],
                         "one\n--Learnora-test-Z\ntwo")

    def test_independent_wire_limits(self):
        raw = exact_pdf()
        self.assertEqual(len(raw),MAX_BYTES)
        padding = MULTIPART_OVERHEAD-len(packet(b"","s.pdf"))
        exact = packet(raw,"s.pdf",pad=padding)
        self.assertEqual(len(exact),MAX_BYTES+MULTIPART_OVERHEAD)
        with patch("tempfile.SpooledTemporaryFile",side_effect=AssertionError), \
                patch("starlette.formparsers.SpooledTemporaryFile",side_effect=AssertionError), \
                patch("tempfile.TemporaryFile",side_effect=AssertionError), \
                patch("tempfile.NamedTemporaryFile",side_effect=AssertionError):
            self.completed([exact[:123],exact[123:]],chunked=True)
        too_big = packet(raw+b"\n","s.pdf")
        self.assertEqual(self.send([too_big[:-len(END)],END],chunked=True)[0],413)
        self.assertEqual(self.send(packet(b"A","s.pdf",pad=padding+1))[0],413)
        self.assertEqual(self.send([exact,b"x"],chunked=True)[0],413)
        self.assertEqual(len(repository.list_documents()),1)

    def test_fail_before_parser_or_write(self):
        with patch.object(routes,"MultipartParser") as parser:
            self.assertEqual(self.send(packet(b"private"),token=False)[0],401)
            with live() as (port,state):
                token = bootstrap(port)["token"]
                with patch.object(guard,"_sync_roots",return_value=None):
                    self.assertEqual(self.send(packet(b"x"),port=port,token=token)[0],503)
            # Isolate the second guard failure from the shared server. The
            # readiness probe itself also uses checked_root and latches closed.
            with live() as (port,state):
                token = bootstrap(port)["token"]
                with patch("backend.app.main._storage_available",return_value=True), \
                        patch.object(guard,"checked_root",side_effect=guard.StorageDenied("test")):
                    self.assertEqual(self.send(packet(b"x"),port=port,token=token)[0],503)
            parser.assert_not_called()
        self.assertFalse(repository.list_documents())

    def test_guard_denies_before_continue(self):
        # Uvicorn emits 100 Continue on the first body read. Send no body and
        # require a final rejection instead, even with a valid bearer token.
        with live() as (port,state):
            token = bootstrap(port)["token"]
            headers = (f"POST {PREFIX}/documents HTTP/1.1\r\nHost: {HOST}:{port}\r\n"
                       f"Origin: http://{HOST}:{port}\r\nAuthorization: Bearer {token}\r\n"
                       f"Content-Type: {MIME}\r\nContent-Length: 50000\r\n"
                       "Expect: 100-continue\r\n\r\n")
            with patch.object(guard,"_sync_roots",return_value=None), \
                    socket.create_connection((HOST,port),timeout=5) as client:
                client.sendall(headers.encode())
                self.assertTrue(client.recv(256).startswith(b"HTTP/1.1 503 "))
            self.assertIsNone(state.ops._reservation)

    def test_readiness_does_not_probe_live_rollback_journal(self):
        doc = repository.insert("fixture.txt","txt","A",[repository.Unit(1,0,1)])
        started = threading.Event()
        check = repository.storage_available

        def observed():
            started.set()
            return check()

        with ThreadPoolExecutor(max_workers=1) as pool, \
                patch.object(repository,"storage_available",side_effect=observed):
            with repository._session() as db, repository._transaction(db):
                db.execute("UPDATE document SET created_utc=created_utc+1 WHERE id=?",(doc.id,))
                self.assertTrue((self.root_path / (repository._NAME+"-journal")).exists())
                poll = pool.submit(request,self.port,"/readiness",self.token)
                self.assertTrue(started.wait(2))
                self.assertFalse(poll.done())
            code, state = poll.result(timeout=5)
            self.assertEqual((code,state["storage"]),(200,"ready"))

    def test_bad_multipart_and_excess_fields(self):
        valid = packet(b"ok")
        for body in (b"",valid[:-7],valid+b"epilogue",valid[:-len(END)]+b"\r\n"+valid,
                     packet(b"x",field="other"),packet(b"x","../secret.txt"),
                     packet(b"x",r"C:\fakepath\secret.txt"),packet(b"x","x.docx"),
                     packet(b"", "x.txt"), packet(b"x",mime="application/pdf"),
                     valid.replace(b"Content-Disposition",b"Other-Header"),
                     valid.replace(b'file"',b'file"; name="file"')):
            with self.subTest(length=len(body)):
                self.assertIn(self.send(body)[0],(400,415,422))
        self.assertEqual(self.send(valid,mime="multipart/form-data")[0],415)
        self.assertFalse(repository.list_documents())

    def test_worker_errors_private_and_atomic(self):
        marker = "marker-private-M5"
        output = io.StringIO()
        with redirect_stdout(output),redirect_stderr(output):
            for raw, name, expected in (
                (b"\xff",marker+".txt","invalid_utf8"),
                (b"bad\x00",marker+".txt","invalid_document"),
                (b"x"*30001,marker+".txt","text_limit"),
                (pdf("ok", "Z"*30000),marker+".pdf","text_limit"),
                (pdf("hidden",encrypted=True),marker+".pdf","encrypted"),
                (b"%PDF-1.4\n"+marker.encode(),marker+".pdf","corrupt_pdf")):
                code,job = self.send(packet(raw,name))
                self.assertEqual(code,202)
                final = self.poll(job["id"])
                self.assertEqual((final["state"],final["error"]["code"]),("failed",expected))
                self.assertNotIn(marker,str(final))
                self.assertNotIn("result",final)
        self.assertNotIn(marker,output.getvalue())
        self.assertFalse(repository.list_documents())

    def test_delete_preconditions_identity_and_invalidation(self):
        with guard.scratch() as original:
            original.write(b"unchanged synthetic bytes")
            original.seek(0)
            job = self.completed(packet(original.read()))
            doc = job["result"]["document"]["id"]
            for headers, code in (({},403),({"X-Confirm-Delete":"yes"},428),
                                  ({"If-Match":'"1"'},403)):
                self.assertEqual(self.remove(doc,headers)[0],code)
            for tag in ('"2"','W/"1"','*','1','"01"','"1", "2"'):
                self.assertEqual(self.remove(doc,{**CONFIRM,"If-Match":tag})[0],412)
            self.assertEqual(request(self.port,"/documents/"+doc,None,"DELETE",CONFIRM)[0],401)
            self.assertEqual(request(self.port,"/documents/"+doc)[0],401)
            self.assertEqual(request(self.port,"/documents")[0],401)
            self.assertEqual(self.remove(doc.upper())[0],404)
            self.assertEqual(self.get_reader(doc)["text"],"unchanged synthetic bytes")
            code, delete = self.remove(doc)
            self.assertEqual(code,202)
            self.assertFalse(delete["cancellable"])
            self.assertEqual(self.poll(delete["id"])["result"],{"deleted":True})
            self.assertEqual(request(self.port,"/operations/"+job["id"],self.token)[0],404)
            self.assertEqual(request(self.port,"/documents/"+doc,self.token)[0],404)
            original.seek(0)
            self.assertEqual(original.read(),b"unchanged synthetic bytes")

    def test_late_worker_result_after_cancel(self):
        started,release = threading.Event(),threading.Event()
        actual = routes.extract

        def late(*args,**options):
            result = actual(*args,**options)
            started.set()
            release.wait(5)
            return result

        with patch.object(routes,"extract",side_effect=late):
            code, job = self.send(packet(b"synthetic"))
            self.assertEqual(code,202)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(self.send(packet(b"other"))[0],409)
                self.assertEqual(request(self.port,"/operations/"+job["id"]+"/cancel",
                                         self.token,"POST")[0],202)
            finally:
                release.set()
            self.assertEqual(self.poll(job["id"])["state"],"cancelled")
        self.assertFalse(repository.list_documents())

    def test_cancel_during_extraction_and_after_barrier(self):
        entered,release = threading.Event(),threading.Event()
        exchange = worker._exchange
        children = []

        def cancellable(proc,data,cancel,deadline):
            children.append(proc)
            entered.set()
            cancel.wait(5)
            return exchange(proc,data,cancel,deadline)

        with patch.object(worker,"_exchange",side_effect=cancellable):
            _, op = self.send(packet(pdf("synthetic"),"sample.pdf"))
            self.assertTrue(entered.wait(3))
            self.assertEqual(request(self.port,"/operations/"+op["id"]+"/cancel",
                                     self.token,"POST")[0],202)
            self.assertEqual(self.poll(op["id"])["state"],"cancelled")
            self.assertIsNotNone(children[0].poll())
            self.assertTrue(children[0].stdin.closed and children[0].stdout.closed)
        self.assertFalse(repository.list_documents())
        entered.clear()
        original = repository.insert

        def commit(*args):
            entered.set()
            release.wait(5)
            return original(*args)

        with patch.object(repository,"insert",side_effect=commit):
            _, op = self.send(packet(b"synthetic"))
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(request(self.port,"/operations/"+op["id"]+"/cancel",
                                         self.token,"POST")[0],409)
            finally:
                release.set()
            self.assertEqual(self.poll(op["id"])["state"],"succeeded")

    def test_disconnect_during_transfer_releases_slot(self):
        headers = (f"POST {PREFIX}/documents HTTP/1.1\r\nHost: {HOST}:{self.port}\r\n"
                   f"Origin: http://{HOST}:{self.port}\r\nAuthorization: Bearer {self.token}\r\n"
                   f"Content-Type: {MIME}\r\nContent-Length: 50000\r\n\r\n")
        with socket.create_connection((HOST,self.port),timeout=5) as client:
            client.sendall(headers.encode()+packet(b"partial")[:-len(END)])
            wait_until(lambda: self.state.ops._reservation is not None)
            self.assertEqual(self.send(packet(b"second"))[0],409)
        wait_until(lambda: self.state.ops._reservation is None)
        self.assertFalse(repository.list_documents())
        self.completed(packet(b"next"))

    def test_delete_waits_for_active_task_and_suppresses_stale_result(self):
        doc = repository.insert("one.txt","txt","A",[repository.Unit(1,0,1)])
        started,release = threading.Event(),threading.Event()

        def task(work):
            started.set()
            work.cancel.wait(5)
            release.wait(5)
            return {"stale":True}

        key = self.state.ops.submit("summary",task,document_id=doc.id,version=1)
        try:
            self.assertTrue(started.wait(2))
            code,job = self.remove(doc.id)
            self.assertEqual(code,202)
            self.assertEqual(request(self.port,"/operations/"+key,self.token)[0],404)
            self.assertFalse(repository.list_documents())
            self.assertEqual(request(self.port,"/operations/"+job["id"]+"/cancel",
                                     self.token,"POST")[0],409)
            self.assertEqual(self.send(packet(b"other"))[0],409)
        finally:
            release.set()
        self.assertEqual(self.poll(job["id"])["state"],"succeeded")
        self.assertEqual(request(self.port,"/operations/"+key,self.token)[0],404)

    def test_interrupted_delete_and_startup_recovery(self):
        doc = repository.insert("one.txt","txt","A",[repository.Unit(1,0,1)])
        with patch.object(repository,"begin_delete",side_effect=repository.RepositoryError("fail")):
            self.assertEqual(self.remove(doc.id)[0],503)
        self.assertEqual(repository.list_documents(),[doc])
        with patch.object(repository,"finish_delete",side_effect=OSError("private-marker")):
            code,job = self.remove(doc.id)
            self.assertEqual(code,202)
            final = self.poll(job["id"])
            self.assertEqual(final["error"]["code"],"cleanup_failed")
            self.assertNotIn("private-marker",str(final))
        self.assertFalse(repository.list_documents())
        with repository._session() as db:
            self.assertEqual(db.execute("SELECT state FROM document").fetchone(),("deleting",))
        with live() as (port,state):
            self.assertEqual(state.storage,"ready")
            self.assertEqual(request(port,"/documents",bootstrap(port)["token"])[1],{"documents":[]})
        with repository._session() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM source_unit").fetchone(),(0,))
