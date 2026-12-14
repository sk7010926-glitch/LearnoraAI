"""In-memory V1 extraction. Public entry point: extract(name, data, ...)."""
import io
import json
import logging
import os
import re
import sys
from dataclasses import dataclass, field

MAX_BYTES = 5 * 1024 * 1024
MAX_REPLY = 1024 * 1024
_CODES = frozenset({"empty", "invalid_utf8", "binary", "type_mismatch", "corrupt_pdf",
                    "encrypted", "no_readable_text", "text_limit", "memory_limit",
                    "result_limit", "file_limit", "worker_failed", "operation_denied",
                    "parser_limit"})


class ExtractionError(RuntimeError):
    """Fixed diagnostic codes only."""


@dataclass(frozen=True)
class Extracted:
    kind: str
    text: str = field(repr=False)
    units: tuple
    unreadable_pages: tuple[int, ...]


def _kind(name, data, mime):
    if (not isinstance(name, str) or not name.strip() or os.path.isreserved(name)
            or re.search(r'[/\\:\x00-\x1f]', name)):
        raise ExtractionError("invalid_name")
    suffix = name[-4:].lower()
    if suffix not in (".pdf", ".txt"):
        raise ExtractionError("unsupported")
    if not name[:-4].strip():
        raise ExtractionError("invalid_name")
    if not isinstance(data, bytes) or not data:
        raise ExtractionError("empty")
    if len(data) > MAX_BYTES:
        raise ExtractionError("file_limit")
    expected = "application/pdf" if suffix == ".pdf" else "text/plain"
    if mime is not None and (not isinstance(mime, str) or
            mime.partition(";")[0].strip().lower() not in (expected, "application/octet-stream")):
        raise ExtractionError("type_mismatch")
    return suffix[1:]


def extract(name, data, *, mime=None, cancel=None, stats=None):
    """Accept immutable bytes only. Return a complete source map, never publish it."""
    from ..storage.repository import MAX_CODE_POINTS, RepositoryError, Unit, validate_source_map
    from .worker import run

    kind = _kind(name, data, mime)
    reply = run(kind, data, MAX_CODE_POINTS, cancel, stats)
    try:
        result = json.loads(reply)
        if isinstance(result, str) and result in _CODES:
            raise ExtractionError(result)
        text, spans = result
        if not isinstance(text, str) or len(text) > MAX_CODE_POINTS:
            raise ExtractionError("invalid_result")
        units = tuple(Unit(i, *span) for i, span in enumerate(spans, 1))
        validate_source_map(name, kind, text, units)
    except (ValueError, TypeError, RepositoryError, RecursionError):
        raise ExtractionError("invalid_result") from None
    if cancel is not None and cancel.is_set():
        raise ExtractionError("cancelled")
    return Extracted(kind, text, units, tuple(u.ordinal for u in units if not u.readable))


def _normalize(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _txt(data, limit):
    try:
        text = _normalize(data.decode("utf-8-sig", errors="strict"))
    except UnicodeDecodeError:
        raise ExtractionError("invalid_utf8") from None
    if text.lstrip().startswith(("%PDF-", "GIF87a", "GIF89a", "{\\rtf", "PK\x03\x04")):
        raise ExtractionError("type_mismatch")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", text):
        raise ExtractionError("binary")
    if len(text) > limit:
        raise ExtractionError("text_limit")
    # Keep line indentation and trailing spaces. Exclude blank separator lines
    # and the last line terminator of each paragraph from its citation bounds.
    spans = []
    start = None
    end = pos = 0
    for line in text.split("\n"):
        if line.strip():
            if start is None:
                start = pos
            end = pos + len(line)
        elif start is not None:
            spans.append((start, end, True))
            start = None
        pos += len(line) + 1
    if start is not None:
        spans.append((start, end, True))
    if not spans:
        raise ExtractionError("no_readable_text")
    return text, spans


def _pdf(data, limit):
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError, LimitReachedError, WrongPasswordError

    if not data.startswith(b"%PDF-"):
        raise ExtractionError("type_mismatch")
    if (not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[\r\n]", data)
            or not data.rstrip(b" \t\r\n").endswith(b"%%EOF")):
        raise ExtractionError("corrupt_pdf")
    pages, spans = [], []
    length = 0
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ExtractionError("encrypted")
        for page in reader.pages:
            text = _normalize(page.extract_text())
            if "\0" in text:
                raise ExtractionError("corrupt_pdf")
            end = length + len(text)
            if end > limit:
                raise ExtractionError("text_limit")
            pages.append(text)
            spans.append((length, end, bool(text.strip())))
            length = end
    except (FileNotDecryptedError, WrongPasswordError):
        raise ExtractionError("encrypted") from None
    except LimitReachedError:
        raise ExtractionError("parser_limit") from None
    except (ExtractionError, MemoryError):
        raise
    except Exception:
        raise ExtractionError("corrupt_pdf") from None
    if not any(span[2] for span in spans):
        raise ExtractionError("no_readable_text")
    return "".join(pages), spans


def _deny_side_effects(event, args):
    if event == "open":
        if args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise ExtractionError("operation_denied")
    if event.startswith(("socket.", "subprocess.", "tempfile.")) or event in (
            "os.system", "os.mkdir", "os.remove", "os.rename", "os.startfile"):
        raise ExtractionError("operation_denied")


_BENIGN_XREF_WARNING = "Xref table not zero-indexed. ID numbers for objects will be corrected."


class _ParserWarnings(logging.Handler):
    """Detect attempted parser repairs without retaining the message or arguments."""
    seen = False

    def emit(self, record):
        if (record.name == "pypdf._reader" and record.msg == _BENIGN_XREF_WARNING
                and not record.args):
            return
        self.seen = True


def _child():
    # Only the worker process runs this function. Never feed exception text
    # back over the result pipe. Imports and parsing happen after job assignment.
    warnings = _ParserWarnings(logging.WARNING)
    logging.getLogger().handlers[:] = [warnings]
    sys.addaudithook(_deny_side_effects)
    try:
        # Wait for the parent to assign the job before allocating the input buffer.
        data = sys.stdin.buffer.read(1) + sys.stdin.buffer.read(MAX_BYTES)
        if not data or len(data) > MAX_BYTES:
            raise ExtractionError("file_limit")
        sys.path.append(sys.argv[1])
        parser = _pdf if sys.argv[2] == "pdf" else _txt
        result = parser(data, int(sys.argv[3]))
        if warnings.seen and sys.argv[2] == "pdf":
            raise ExtractionError("corrupt_pdf")
        reply = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf8")
        if len(reply) > MAX_REPLY:
            raise ExtractionError("result_limit")
    except ExtractionError as exc:
        code = str(exc)
        reply = json.dumps(code if code in _CODES else "worker_failed").encode()
    except MemoryError:
        reply = b'"memory_limit"'
    except Exception:
        reply = b'"worker_failed"'
    sys.stdout.buffer.write(reply)


if __name__ == "__main__":
    _child()
