"""Single-slot in-memory coordinator. No public task submission endpoint."""
import json
import threading
import time
from contextlib import contextmanager
from uuid import UUID, uuid4

from .session import Fault

TTL = 300
CAPACITY = 32
MAX_RESULT = 1024 * 1024
_STAGES = {"validating", "extracting", "indexing", "selecting", "verifying", "cleaning"}


def _identity(key, version):
    if (not isinstance(key, str) or len(key) != 36 or str(UUID(key, version=4)) != key
            or type(version) is not int or not 0 < version < 2**63):
        raise ValueError("invalid_identity")
    return key, version


class Work:
    """A worker must stop on cancel, finish cleanup, then return or raise."""

    def __init__(self, lock, launch, kind, document_id, version):
        self._lock = lock
        self.cancel = threading.Event()
        self.committing = False
        self.expires = None
        self.delivered = False
        self.payload = None
        self.info = dict(id=str(uuid4()), launchId=launch, kind=kind, state="queued",
                         stage="validating", completed=0, cancellable=kind != "delete",
                         warnings=[])
        if document_id is not None:
            self.info.update(documentId=document_id, version=version)

    def progress(self, stage, completed=0, total=None):
        if (stage not in _STAGES or type(completed) is not int or completed < 0
                or total is not None and (type(total) is not int or total < completed)):
            raise ValueError("invalid_progress")
        with self._lock:
            if self.info["state"] != "running" or self.committing:
                return False
            self.info.update(stage=stage, completed=completed)
            self.info.pop("total", None)
            if total is not None:
                self.info["total"] = total
            return True

    def begin_commit(self, *, warnings=()):
        """Call immediately before irreversible work. False means do not commit."""
        with self._lock:
            if self.info["state"] != "running" or self.committing or self.cancel.is_set():
                return False
            self.committing = True
            self.info["warnings"] = list(warnings)
            self.info.update(cancellable=False, stage="committing", completed=0)
            self.info.pop("total", None)
            return True


class Operations:
    def __init__(self, launch, *, clock=time.monotonic, current=None):
        self._launch = launch
        self._clock = clock
        self._current = current
        self._lock = threading.RLock()
        self._reservation = None
        self._jobs = {}
        self._active = None
        self._thread = None
        self._closed = False
        self._ready = False

    def _purge(self):
        now = self._clock()
        for key, job in list(self._jobs.items()):
            if job.expires is not None and now >= job.expires:
                del self._jobs[key]

    def _free_history_slot(self):
        """Retain undisclosed results, evict the oldest delivered terminal status under pressure."""
        if len(self._jobs) < CAPACITY:
            return
        for key, job in list(self._jobs.items()):
            if job.delivered and job.expires is not None and job is not self._active:
                del self._jobs[key]
                job.payload = None
                return

    def purge(self):
        with self._lock:
            self._purge()

    def _discard(self, job):
        self._jobs.pop(job.info["id"], None)
        job.payload = None
        if job is self._active and job.info["cancellable"]:
            job.info.update(state="cancelling", cancellable=False)
            job.cancel.set()

    def storage(self, ready):
        with self._lock:
            self._ready = ready and not self._closed
            if not self._ready:
                for job in list(self._jobs.values()):
                    self._discard(job)

    def invalidate(self, document_id):
        with self._lock:
            for job in list(self._jobs.values()):
                if job.info.get("documentId") == document_id and job.info["kind"] != "delete":
                    self._discard(job)

    def _valid(self, job):
        if self._jobs.get(job.info["id"]) is not job:
            return False
        if "documentId" not in job.info or job.info["kind"] == "delete":
            return True
        try:
            return bool(self._current and self._current(job.info["documentId"], job.info["version"]))
        except Exception:
            return False

    def _capacity(self, reservation=None):
        self._purge()
        if not self._ready:
            raise Fault("storage_blocked")
        if self._reservation is not reservation or self._active:
            raise Fault("busy")
        self._free_history_slot()
        if len(self._jobs) >= CAPACITY:
            raise Fault("busy")

    @contextmanager
    def reserve_upload(self):
        with self._lock:
            self._capacity()
            ticket = self._reservation = object()
        try:
            yield ticket
        finally:
            with self._lock:
                if self._reservation is ticket:
                    self._reservation = None

    def delete(self, document_id, version, begin, finish):
        """Serialize durable intent with admission, cancellation and result invalidation."""
        _identity(document_id, version)
        with self._lock:
            self._purge()
            if not self._ready:
                raise Fault("storage_blocked")
            active = self._active
            if self._reservation or (active and (active.info.get("documentId") != document_id
                                               or active.info["kind"] == "delete"
                                               or active.committing)):
                raise Fault("busy")
            self._free_history_slot()
            if len(self._jobs) >= CAPACITY and not any(
                    j.info.get("documentId") == document_id and j.info["kind"] != "delete"
                    for j in self._jobs.values()):
                raise Fault("busy")
            begin()
            self.invalidate(document_id)
            prior = self._thread if active else None
            self._active = None

            def cleanup(work):
                if prior:
                    prior.join()
                work.progress("cleaning")
                try:
                    finish()
                except Exception:
                    raise Fault("cleanup_failed") from None
                return {"deleted": True}

            try:
                return self.submit("delete", cleanup, document_id=document_id, version=version)
            except Fault:
                raise Fault("cleanup_failed") from None

    def submit(self, kind, task, *, document_id=None, version=None, reservation=None):
        """Internal only. Tasks are trusted callables, never supplied by clients."""
        if kind not in ("import", "summary", "question", "delete"):
            raise ValueError("invalid_kind")
        if kind != "import":
            _identity(document_id, version)
        elif document_id is not None or version is not None:
            raise ValueError("premature_identity")
        with self._lock:
            self._capacity(reservation)
            self._reservation = None
            job = Work(self._lock, self._launch, kind, document_id, version)
            key = job.info["id"]
            self._jobs[key] = self._active = job
            self._thread = threading.Thread(target=self._run, args=(job, task), daemon=True)
            try:
                self._thread.start()
            except Exception:
                self._discard(job)
                self._active = self._thread = None
                raise Fault("operation_failed") from None
            return key

    def _run(self, job, task):
        failure = None
        payload = None
        imported = None
        try:
            with self._lock:
                start = not job.cancel.is_set()
                if start:
                    job.info.update(state="running")
            if start:
                result = task(job)
                if not job.cancel.is_set():
                    if not isinstance(result, dict):
                        raise ValueError("invalid_result")
                    payload = json.dumps(result, allow_nan=False, ensure_ascii=False).encode()
                    if len(payload) > MAX_RESULT:
                        raise ValueError("result_limit")
                    if job.info["kind"] == "import" and "document" in result:
                        doc = result["document"]
                        imported = _identity(doc["id"], doc["version"])
        except Fault as fault:
            failure = fault.error
        except Exception:
            failure = Fault("operation_failed").error
        finally:
            with self._lock:
                if imported and not job.cancel.is_set():
                    job.info.update(documentId=imported[0], version=imported[1])
                if not self._valid(job):
                    self._discard(job)
                elif failure:
                    job.info.update(state="failed", error=failure)
                elif job.cancel.is_set():
                    job.info.update(state="cancelled")
                elif payload is not None:
                    job.info.update(state="succeeded")
                    job.payload = payload
                else:
                    self._discard(job)
                job.info["cancellable"] = False
                job.expires = self._clock() + TTL
                if self._active is job:
                    self._active = None

    def _get(self, key):
        self._purge()
        if not self._ready:
            raise Fault("storage_blocked")
        job = self._jobs.get(key)
        if job is None:
            raise Fault("missing")
        return job

    @staticmethod
    def _snapshot(job):
        result = dict(job.info)
        if job.payload is not None:
            result["result"] = json.loads(job.payload)
        return result

    def status(self, key):
        with self._lock:
            job = self._get(key)
            if not self._valid(job):
                self._discard(job)
                raise Fault("missing")
            snapshot = self._snapshot(job)
            if job.expires is not None:
                job.delivered = True
            return snapshot

    def cancel(self, key):
        with self._lock:
            job = self._get(key)
            if not self._valid(job):
                self._discard(job)
                raise Fault("missing")
            if job.info["cancellable"]:
                job.info.update(state="cancelling", cancellable=False)
                job.cancel.set()
            if job.info["state"] not in ("cancelled", "cancelling"):
                raise Fault("not_cancellable")
            return self._snapshot(job)

    def close(self):
        with self._lock:
            self._closed = True
        self.storage(False)
        if self._thread:
            self._thread.join(timeout=2)
