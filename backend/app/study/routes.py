"""Local V1 study routes: grounded Q&A and extractive summaries."""
import asyncio
import json
import re
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.requests import ClientDisconnect

from ..inference import ollama
from ..session import JSON_LIMIT, Fault
from ..storage import guard, repository
from . import retrieval, validation

router = APIRouter()
_IF_MATCH = re.compile(r'"([1-9][0-9]{0,18})"')


def _identifier(value):
    try:
        if str(UUID(value, version=4)) == value:
            return value
    except ValueError:
        pass
    raise Fault("missing")


def _if_match(request):
    tag = request.headers.get("if-match")
    if tag is None:
        raise Fault("precondition")
    match = _IF_MATCH.fullmatch(tag)
    if not match or int(match[1]) >= 2**63:
        raise Fault("stale_document")
    return int(match[1])


def _storage_error(err):
    if isinstance(err, repository.RepositoryError):
        if str(err) == "unavailable":
            return Fault("missing")
        if str(err) == "stale_document":
            return Fault("stale_document")
    return Fault("storage_blocked")


def _inference_error(err):
    code = str(err)
    if code in ("inference_unavailable", "timeout", "context_overflow", "invalid_model_output"):
        return Fault(code)
    return Fault("operation_failed")


def _warnings(ordinals):
    return [dict(code="unreadable_page", ordinal=i) for i in ordinals]


def _serialize_range(span):
    return {"ordinal": span.ordinal, "startCp": span.start_cp, "endCp": span.end_cp}


def _serialize_result(result):
    payload = {
        "outcome": result.outcome,
        "points": [
            {
                "documentId": c.document_id,
                "version": c.version,
                "range": _serialize_range(c.span),
                "excerpt": c.excerpt,
            }
            for c in result.points
        ],
        "coverage": {
            "partial": result.coverage.partial,
            "reviewed": [_serialize_range(s) for s in result.coverage.reviewed],
            "omitted": [_serialize_range(s) for s in result.coverage.omitted],
            "unreadable": list(result.coverage.unreadable),
        },
        "aiWarning": True,
    }
    if result.reason is not None:
        payload["reason"] = result.reason
    return payload


async def _read_question(request):
    declared = int(request.headers.get("content-length", "0"))
    buf = bytearray()
    try:
        async with asyncio.timeout(2):
            async for chunk in request.stream():
                if len(buf) + len(chunk) > JSON_LIMIT:
                    raise Fault("too_large")
                buf.extend(chunk)
    except TimeoutError:
        raise Fault("timeout") from None
    except ClientDisconnect:
        raise Fault("invalid_request") from None
    if len(buf) != declared:
        raise Fault("invalid_request")
    try:
        data = json.loads(bytes(buf).decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Fault("invalid_request") from None
    if not isinstance(data, dict) or set(data) != {"question"} or not isinstance(data["question"], str):
        raise Fault("invalid_request")
    return data["question"]


def _run_study(work, doc_id, version, question, plan):
    total = len(plan.windows)
    work.progress("selecting", 0, total)
    reviewed = []
    selected_citations = []
    unknown_windows = 0

    for idx, window in enumerate(plan.windows):
        if work.cancel.is_set():
            return {}
        try:
            current = repository.read(doc_id)
        except (guard.StorageDenied, repository.RepositoryError) as err:
            raise _storage_error(err) from None
        if current.document.version != version:
            raise Fault("stale_document")
        try:
            selection = ollama.select_passages(window, question, cancel=work.cancel)
        except ollama.InferenceError as err:
            if work.cancel.is_set() and str(err) == "cancelled":
                return {}
            raise _inference_error(err) from None
        reviewed.append(idx)
        if selection.unknown:
            unknown_windows += 1
        else:
            selected_citations.extend(selection.citations)
        work.progress("selecting", idx + 1, total)

    if work.cancel.is_set():
        return {}
    work.progress("verifying")
    try:
        current = repository.read(doc_id)
    except (guard.StorageDenied, repository.RepositoryError) as err:
        raise _storage_error(err) from None
    if current.document.version != version:
        raise Fault("stale_document")

    if total == 0:
        result = validation.evaluate(plan, current, ())
    elif question is not None:
        if unknown_windows == total:
            result = validation.evaluate(plan, current, reviewed, selected=[])
        else:
            result = validation.evaluate(plan, current, reviewed, selected=selected_citations)
            if result.outcome == "uncertain" and result.reason in (
                "missing_evidence",
                "insufficient_coverage",
            ):
                recovered = validation.evaluate(plan, current, reviewed)
                if recovered.outcome == "supported":
                    result = recovered
    else:
        if unknown_windows == total:
            result = validation.evaluate(plan, current, reviewed, selected=[])
        else:
            result = validation.evaluate(plan, current, reviewed, selected=selected_citations)
            if len(result.points) < 3:
                recovered = validation.evaluate(plan, current, reviewed)
                if len(recovered.points) > len(result.points):
                    result = recovered

    if not work.begin_commit(warnings=_warnings(result.coverage.unreadable)):
        return {}
    try:
        current = repository.read(doc_id)
    except (guard.StorageDenied, repository.RepositoryError) as err:
        raise _storage_error(err) from None
    if current.document.version != version:
        raise Fault("stale_document")
    return _serialize_result(result)


def _submit_study(request, doc_id, version, kind, question):
    try:
        source = repository.read(doc_id)
    except (guard.StorageDenied, repository.RepositoryError) as err:
        raise _storage_error(err) from None
    if source.document.version != version:
        raise Fault("stale_document")
    if not ollama.check_readiness():
        raise Fault("inference_unavailable")
    try:
        plan = retrieval.prepare(source, question)
    except ValueError as err:
        code = str(err)
        if code == "blank_question":
            raise Fault("blank_question") from None
        if code in ("question_too_long", "invalid_question"):
            raise Fault("context_overflow") from None
        raise Fault("invalid_document") from None

    ops = request.app.state.ops
    key = ops.submit(
        kind,
        lambda work: _run_study(work, doc_id, version, plan.question, plan),
        document_id=doc_id,
        version=version,
    )
    return ops.status(key)


@router.post("/documents/{id}/summaries", status_code=202)
def summaries(id: str, request: Request):
    doc_id = _identifier(id)
    version = _if_match(request)
    return _submit_study(request, doc_id, version, "summary", None)


@router.post("/documents/{id}/questions", status_code=202)
async def questions(id: str, request: Request):
    doc_id = _identifier(id)
    version = _if_match(request)
    raw_question = await _read_question(request)
    if not retrieval.normalize(raw_question):
        raise Fault("blank_question")
    if len(raw_question) > retrieval.CONTEXT:
        raise Fault("context_overflow")
    return await asyncio.to_thread(_submit_study, request, doc_id, version, "question", raw_question)
