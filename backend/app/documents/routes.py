"""Local V1 document routes. Multipart data never goes through form-file spooling."""
import asyncio
import logging
import re
from uuid import UUID

from fastapi import APIRouter, Request, Response
from python_multipart import MultipartParser
from starlette.requests import ClientDisconnect

from ..session import MULTIPART_OVERHEAD, Fault
from ..storage import guard, repository
from .extract import MAX_BYTES, ExtractionError, _kind, extract

router = APIRouter()
_MAX_BODY = MAX_BYTES + MULTIPART_OVERHEAD
_BOUNDARY = re.compile(r'multipart/form-data\s*;\s*boundary=(?P<q>"?)([a-z0-9_.+-]{1,70})(?P=q)', re.I)
_DISPOSITION = re.compile(
    rb'(?i:form-data);\s*name="file";\s*filename="([^"\x00-\x1f\x7f]+)"')
_QUIET = logging.Logger("learnora.multipart", level=logging.CRITICAL)


def _document(doc):
    return dict(id=doc.id, version=doc.version, displayName=doc.display_name,
                kind=doc.kind, createdUtc=doc.created_utc)


def _warnings(numbers):
    return [dict(code="unreadable_page", ordinal=i) for i in numbers]


def _identifier(value):
    try:
        if str(UUID(value, version=4)) == value:
            return value
    except ValueError:
        pass
    raise Fault("missing")


def _storage_error(err):
    if isinstance(err, repository.RepositoryError):
        if str(err) == "unavailable":
            return Fault("missing")
        if str(err) == "stale_document":
            return Fault("stale_document")
    return Fault("storage_blocked")


def _input_error(err):
    code = str(err)
    if code in {"type_mismatch", "unsupported"}:
        return Fault("unsupported")
    if code in {"invalid_name", "empty", "binary", "invalid_result"}:
        return Fault("invalid_document")
    if code in {"file_limit", "text_limit", "invalid_utf8", "encrypted", "corrupt_pdf",
                "no_readable_text", "timeout", "memory_limit", "parser_limit"}:
        return Fault(code)
    return Fault("operation_failed")


def _metadata(head, boundary):
    lines = head.split(b"\r\n")
    if lines[0] != b"--" + boundary:
        raise Fault("invalid_request")
    headers = {}
    for line in lines[1:]:
        key, sep, value = line.partition(b":")
        key = key.lower()
        if not sep or key in headers or key not in (b"content-disposition", b"content-type"):
            raise Fault("invalid_request")
        headers[key] = value.strip(b" \t")
    match = _DISPOSITION.fullmatch(headers.get(b"content-disposition", b""))
    if not match:
        raise Fault("invalid_request")
    name = match[1].decode("utf-8")
    mime = headers.get(b"content-type", b"application/octet-stream").decode("ascii")
    return name, mime


async def _receive(request):
    """Count wire payload and actual file separately, including chunked requests."""
    match = _BOUNDARY.fullmatch(request.headers.get("content-type", ""))
    if not match:
        raise Fault("unsupported")
    declared = request.headers.get("content-length")
    if declared is not None and int(declared) > _MAX_BODY:
        raise Fault("too_large")
    boundary = match[2].encode("ascii")
    closing = b"\r\n--" + boundary + b"--"
    prefix, file = bytearray(), bytearray()
    total = parts = header_size = 0
    ended = False
    tail = b""

    def begin():
        nonlocal parts
        parts += 1
        if parts != 1:
            raise Fault("invalid_request")

    def append(chunk, start, end):
        if len(file) + end - start > MAX_BYTES:
            raise Fault("file_limit")
        file.extend(memoryview(chunk)[start:end])

    def end():
        nonlocal ended
        ended = True

    # Use byte callbacks only. No UploadFile, request.form(), File or temp path.
    parser = MultipartParser(boundary, {"on_part_begin": begin, "on_part_data": append,
                                       "on_end": end}, max_header_count=2,
                             max_header_size=MULTIPART_OVERHEAD)
    parser.logger = _QUIET
    try:
        async for chunk in request.stream():
            total += len(chunk)
            if total > _MAX_BODY:
                raise Fault("too_large")
            if not header_size:
                prefix.extend(chunk[:MULTIPART_OVERHEAD-len(prefix)])
                pos = prefix.find(b"\r\n\r\n")
                if pos >= 0:
                    header_size = pos + 4
                    if header_size + len(closing) > MULTIPART_OVERHEAD:
                        raise Fault("too_large")
                    name, mime = _metadata(bytes(prefix[:pos]), boundary)
                    prefix.clear()
                elif len(prefix) == MULTIPART_OVERHEAD:
                    raise Fault("too_large")
            tail = (tail + chunk[-len(closing)-2:])[-len(closing)-2:]
            if chunk and parser.write(chunk) != len(chunk):
                raise Fault("invalid_request")
        parser.finalize()
        overhead = total - len(file)
        if overhead > MULTIPART_OVERHEAD:
            raise Fault("too_large")
        trailer = closing + b"\r\n" if tail.endswith(b"\r\n") else closing
        if (not header_size or parts != 1 or not ended or not tail.endswith(trailer)
                or overhead != header_size + len(trailer)
                or declared is not None and int(declared) != total):
            raise Fault("invalid_request")
        data = bytes(file)
        _kind(name, data, mime)
        return name, data, mime
    except ExtractionError as err:
        raise _input_error(err) from None
    except (ValueError, ClientDisconnect):
        raise Fault("invalid_request") from None
    finally:
        file.clear()
        parser.close()


def _import(work, name, data, mime):
    try:
        work.progress("extracting")
        result = extract(name, data, mime=mime, cancel=work.cancel)
        if not work.begin_commit(warnings=_warnings(result.unreadable_pages)):
            return {}
        doc = repository.insert(name, result.kind, result.text, result.units)
        return {"document": _document(doc)}
    except ExtractionError as err:
        if work.cancel.is_set() and str(err) == "cancelled":
            return {}
        raise _input_error(err) from None
    except (guard.StorageDenied, repository.RepositoryError) as err:
        raise _storage_error(err) from None


@router.post("/documents", status_code=202)
async def upload(request: Request):
    ops = request.app.state.ops
    try:
        with ops.reserve_upload() as ticket, guard.checked_root():
            async with asyncio.timeout(60):
                name, data, mime = await _receive(request)
            if await request.is_disconnected():
                raise Fault("invalid_request")
            key = ops.submit("import", lambda w: _import(w, name, data, mime),
                             reservation=ticket)
            return ops.status(key)
    except TimeoutError:
        raise Fault("timeout") from None
    except guard.StorageDenied:
        raise Fault("storage_blocked") from None


@router.get("/documents")
def library():
    try:
        return {"documents": [_document(doc) for doc in repository.list_documents()]}
    except (guard.StorageDenied, repository.RepositoryError) as err:
        raise _storage_error(err) from None


@router.get("/documents/{id}")
def reader(id: str, response: Response):
    try:
        source = repository.read(_identifier(id))
    except (guard.StorageDenied, repository.RepositoryError) as err:
        raise _storage_error(err) from None
    response.headers["ETag"] = f'"{source.document.version}"'
    return dict(document=_document(source.document), text=source.text,
                units=[dict(ordinal=u.ordinal, startCp=u.start_cp, endCp=u.end_cp,
                            readable=u.readable) for u in source.units],
                warnings=_warnings(u.ordinal for u in source.units if not u.readable))


@router.delete("/documents/{id}", status_code=202)
def delete(id: str, request: Request):
    doc_id = _identifier(id)
    if request.headers.get("x-confirm-delete") != "yes":
        raise Fault("forbidden")
    tag = request.headers.get("if-match")
    if tag is None:
        raise Fault("precondition")
    if not re.fullmatch(r'"[1-9][0-9]{0,18}"', tag) or int(tag[1:-1]) >= 2**63:
        raise Fault("stale_document")
    version = int(tag[1:-1])
    ops = request.app.state.ops
    try:
        key = ops.delete(doc_id, version, lambda: repository.begin_delete(doc_id, version),
                         lambda: repository.finish_delete(doc_id))
        return ops.status(key)
    except (guard.StorageDenied, repository.RepositoryError) as err:
        raise _storage_error(err) from None
