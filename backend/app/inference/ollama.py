"""Local-only Ollama adapter for Gemma 3 1B. No proxy, redirects, or model pulls."""
import http.client
import json
import socket
import threading
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from ..study.retrieval import CONTEXT, OUTPUT, Citation

HOST = "127.0.0.1"
PORT = 11434
MODEL = "gemma3:1b"
DIGEST = "97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c"
TEMPLATE_RESERVE = 64
COLD_CEILING = 240.0
INACTIVITY_TIMEOUT = 30.0
READINESS_TIMEOUT = 2.0
PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "evidence-selection.md"


class InferenceError(RuntimeError):
    """Fixed diagnostic codes only. Never include prompts or model prose."""


@dataclass(frozen=True, slots=True)
class Selection:
    citations: tuple[Citation, ...]
    unknown: bool
    prompt_tokens: int
    output_tokens: int


def _system_prompt():
    return PROMPT_PATH.read_text(encoding="utf-8")


def budget_check(system_text, prompt_text):
    """Verify worst-case UTF-8 byte budget leaves at least OUTPUT tokens in CONTEXT."""
    used = len(system_text.encode("utf-8")) + len(prompt_text.encode("utf-8")) + TEMPLATE_RESERVE
    if used > CONTEXT - OUTPUT:
        raise InferenceError("context_overflow")
    return used


def check_readiness(timeout=READINESS_TIMEOUT):
    """Verify local Ollama is reachable and serves the approved Gemma 3 1B digest."""
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        conn.request("GET", "/api/tags", headers={"Accept": "application/json"})
        resp = conn.getresponse()
        if resp.status != 200:
            return False
        data = json.loads(resp.read(256 * 1024).decode("utf-8"))
        models = data.get("models")
        if not isinstance(models, list):
            return False
        return any(
            isinstance(item, dict)
            and (item.get("name") == MODEL or item.get("model") == MODEL)
            and item.get("digest") == DIGEST
            for item in models
        )
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def _close_connection(conn):
    sock = getattr(conn, "sock", None)
    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    try:
        conn.close()
    except OSError:
        pass


def _stream_generate(body, *, cancel, total_timeout, inactivity_timeout):
    """Stream /api/generate with bounded cold ceiling, inactivity limit, and cancel."""
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    conn = http.client.HTTPConnection(HOST, PORT, timeout=max(total_timeout, 1.0))
    done = threading.Event()
    state = {"text": [], "final": None, "error": None, "last_activity": None}
    lock = threading.Lock()

    def reader():
        try:
            conn.request(
                "POST",
                "/api/generate",
                body=payload,
                headers={"Content-Type": "application/json"},
            )
            resp = conn.getresponse()
            if resp.status != 200:
                state["error"] = "inference_unavailable"
                return
            while True:
                line = resp.readline()
                if not line:
                    break
                event = json.loads(line.decode("utf-8"))
                if not isinstance(event, dict) or "error" in event:
                    state["error"] = "inference_unavailable"
                    return
                with lock:
                    state["last_activity"] = monotonic()
                chunk = event.get("response", "")
                if not isinstance(chunk, str):
                    state["error"] = "invalid_model_output"
                    return
                if chunk:
                    state["text"].append(chunk)
                if event.get("done"):
                    state["final"] = event
                    return
        except (OSError, http.client.HTTPException):
            if not state["error"]:
                state["error"] = "inference_unavailable"
        except (ValueError, UnicodeDecodeError):
            state["error"] = "invalid_model_output"
        finally:
            done.set()

    thread = threading.Thread(target=reader, daemon=True)
    start = monotonic()
    total_deadline = start + total_timeout
    thread.start()
    try:
        while not done.wait(0.05):
            if cancel is not None and cancel.is_set():
                _close_connection(conn)
                raise InferenceError("cancelled")
            now = monotonic()
            if now >= total_deadline:
                _close_connection(conn)
                raise InferenceError("timeout")
            with lock:
                last = state["last_activity"]
            if last is not None and now - last >= inactivity_timeout:
                _close_connection(conn)
                raise InferenceError("timeout")
        if cancel is not None and cancel.is_set():
            raise InferenceError("cancelled")
        if state["error"]:
            raise InferenceError(state["error"])
        if not state["final"] or not state["final"].get("done"):
            raise InferenceError("invalid_model_output")
        return "".join(state["text"]), state["final"]
    finally:
        _close_connection(conn)
        thread.join(2)


def select_passages(
    window,
    question=None,
    *,
    cancel=None,
    total_timeout=COLD_CEILING,
    inactivity_timeout=INACTIVITY_TIMEOUT,
):
    """Run constrained JSON evidence selection on one bounded window."""
    if not window.passages:
        raise ValueError("empty_window")
    choices = {f"P{i}": p.citation for i, p in enumerate(window.passages, 1)}
    passages_payload = {label: cit.excerpt for label, cit in choices.items()}
    prompt_text = json.dumps(
        {"task": question or "summary", "passages": passages_payload},
        ensure_ascii=False,
    )
    system_text = _system_prompt()
    budget_check(system_text, prompt_text)

    max_items = 1 if question else min(5, len(choices))
    schema = {
        "type": "object",
        "properties": {
            "ids": {
                "type": "array",
                "minItems": 1,
                "maxItems": max_items,
                "items": {"type": "string", "enum": [*choices, "UNKNOWN"]},
            }
        },
        "required": ["ids"],
        "additionalProperties": False,
    }
    body = {
        "model": MODEL,
        "system": system_text,
        "prompt": prompt_text,
        "stream": True,
        "format": schema,
        "keep_alive": "5m",
        "options": {
            "num_ctx": CONTEXT,
            "num_predict": OUTPUT,
            "temperature": 0,
            "seed": 42,
        },
    }
    raw_text, final = _stream_generate(
        body,
        cancel=cancel,
        total_timeout=total_timeout,
        inactivity_timeout=inactivity_timeout,
    )

    if final.get("done_reason") == "length":
        raise InferenceError("context_overflow")
    prompt_tokens = final.get("prompt_eval_count")
    output_tokens = final.get("eval_count")
    if (
        type(prompt_tokens) is not int
        or type(output_tokens) is not int
        or prompt_tokens < 0
        or output_tokens < 0
        or prompt_tokens + OUTPUT > CONTEXT
        or prompt_tokens + output_tokens > CONTEXT
    ):
        raise InferenceError("context_overflow")

    try:
        data = json.loads(raw_text)
    except ValueError:
        raise InferenceError("invalid_model_output") from None
    if not isinstance(data, dict) or set(data) != {"ids"}:
        raise InferenceError("invalid_model_output")
    ids = data["ids"]
    if not isinstance(ids, list) or not 1 <= len(ids) <= max_items:
        raise InferenceError("invalid_model_output")
    if not all(isinstance(k, str) and (k in choices or k == "UNKNOWN") for k in ids):
        raise InferenceError("invalid_model_output")
    if "UNKNOWN" in ids:
        if len(ids) != 1:
            raise InferenceError("invalid_model_output")
        return Selection((), True, prompt_tokens, output_tokens)
    selected = tuple(choices[k] for k in dict.fromkeys(ids))
    return Selection(selected, False, prompt_tokens, output_tokens)
