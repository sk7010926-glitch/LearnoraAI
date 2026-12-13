"""One bounded Windows extraction process, with no inherited document paths."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import sysconfig
from threading import Event, Lock, Thread
from time import monotonic

from ..storage.guard import checked_root
from .extract import ExtractionError, MAX_REPLY

_MEMORY = 256 * 1024 * 1024
_TIMEOUT = 15.0
_SLOT = Lock()
_kernel = c.WinDLL("kernel32", use_last_error=True)


@dataclass
class Stats:
    elapsed: float = 0
    peak_commit: int = 0


class _BasicLimits(c.Structure):
    _fields_ = [("per_process_time", c.c_int64), ("per_job_time", c.c_int64),
                ("flags", w.DWORD), ("min_ws", c.c_size_t), ("max_ws", c.c_size_t),
                ("processes", w.DWORD), ("affinity", c.c_size_t),
                ("priority", w.DWORD), ("scheduling", w.DWORD)]


class _Limits(c.Structure):
    _fields_ = [("basic", _BasicLimits), ("io", c.c_uint64 * 6),
                ("process_memory", c.c_size_t), ("job_memory", c.c_size_t),
                ("peak_process", c.c_size_t), ("peak_job", c.c_size_t)]


def _api(name, result, *args):
    fn = getattr(_kernel, name)
    fn.restype, fn.argtypes = result, args
    return fn


_create = _api("CreateJobObjectW", w.HANDLE, c.c_void_p, w.LPCWSTR)
_set = _api("SetInformationJobObject", w.BOOL, w.HANDLE, c.c_int, c.POINTER(_Limits), w.DWORD)
_query = _api("QueryInformationJobObject", w.BOOL, w.HANDLE, c.c_int,
              c.POINTER(_Limits), w.DWORD, c.c_void_p)
_assign = _api("AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE)
_close = _api("CloseHandle", w.BOOL, w.HANDLE)
_EXTENDED_LIMITS = 9
_FLAGS = 0x2000 | 0x100 | 0x08  # kill on job close, process memory, active processes


def _limits(job):
    limits = _Limits()
    if not _query(job, _EXTENDED_LIMITS, c.byref(limits), c.sizeof(limits), None):
        raise ExtractionError("containment_failed")
    return limits


def _configure(job):
    limits = _Limits()
    limits.basic.flags = _FLAGS
    limits.basic.processes = 1
    limits.process_memory = _MEMORY
    if not _set(job, _EXTENDED_LIMITS, c.byref(limits), c.sizeof(limits)):
        raise ExtractionError("containment_failed")
    actual = _limits(job)
    if (actual.basic.flags & _FLAGS != _FLAGS or actual.basic.processes != 1
            or actual.process_memory != _MEMORY):
        raise ExtractionError("containment_failed")


def _check(cancel, deadline):
    if cancel is not None and cancel.is_set():
        raise ExtractionError("cancelled")
    if monotonic() >= deadline:
        raise ExtractionError("timeout")


def _exchange(proc, data, cancel, deadline):
    # Windows pipe writes can block. Keep cancellation and the timer on the
    # supervising thread, including while the worker reads the upload.
    done = Event()
    replies = []

    def communicate():
        try:
            replies.append(proc.communicate(data)[0])
        except (OSError, ValueError):
            pass
        finally:
            done.set()

    thread = Thread(target=communicate, daemon=True)
    thread.start()
    try:
        while not done.wait(0.05):
            _check(cancel, deadline)
        _check(cancel, deadline)
        if proc.returncode or not replies or not 0 < len(replies[0]) <= MAX_REPLY:
            raise ExtractionError("worker_failed")
        return replies[0]
    finally:
        if proc.poll() is None:
            proc.kill()
        thread.join(2)
        if thread.is_alive() or proc.poll() is None:
            raise ExtractionError("cleanup_failed")


def _launch(kind, data, limit, cancel, stats, deadline):
    job = _create(None, None)
    if not job:
        raise ExtractionError("containment_failed")
    proc = None
    try:
        _configure(job)
        # Use the real interpreter, not a venv redirector which can spawn an
        # unassigned interpreter. Load only this venv's package directory.
        command = [sys._base_executable, "-I", "-S", "-B",
                   str(Path(__file__).with_name("extract.py")),
                   sysconfig.get_path("purelib"), kind, str(limit)]
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        if not _assign(job, int(proc._handle)):
            raise ExtractionError("containment_failed")
        _check(cancel, deadline)
        return _exchange(proc, data, cancel, deadline)
    finally:
        try:
            if proc is not None:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=2)
                proc.stdin.close()
                proc.stdout.close()
            if stats is not None:
                stats.peak_commit = _limits(job).peak_process
        finally:
            _close(job)


def run(kind, data, limit, cancel, stats):
    if not _SLOT.acquire(blocking=False):
        raise ExtractionError("busy")
    start = monotonic()
    try:
        deadline = start + _TIMEOUT
        _check(cancel, deadline)
        with checked_root():
            _check(cancel, deadline)
            return _launch(kind, data, limit, cancel, stats, deadline)
    except (OSError, subprocess.SubprocessError):
        raise ExtractionError("worker_failed") from None
    finally:
        _SLOT.release()
        if stats is not None:
            stats.elapsed = monotonic() - start
