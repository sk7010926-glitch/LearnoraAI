"""Launch-scoped browser boundary. No request data in diagnostics."""
import re
import secrets
from uuid import uuid4

HOST = "127.0.0.1"
PORT = 8000
PREFIX = "/api/v1"
JSON_LIMIT = MULTIPART_OVERHEAD = 16 * 1024
_QUESTION_PATH = re.compile(re.escape(PREFIX) + r"/documents/[^/]+/questions")

_MESSAGES = {
    "forbidden": (403, "Open the trusted local application."),
    "unauthorized": (401, "Start a new local session."),
    "invalid_request": (400, "Check the request format."),
    "too_large": (413, "Reduce the request size."),
    "file_limit": (413, "Choose a file no larger than 5 MiB."),
    "text_limit": (422, "Choose a document with at most 30,000 extracted characters."),
    "blank_question": (422, "Enter a nonblank question."),
    "context_overflow": (422, "The request exceeded the 4,096-token local context budget."),
    "unsupported": (415, "Choose a text-based PDF or UTF-8 TXT file."),
    "invalid_document": (422, "Check the file name, format and readable text."),
    "invalid_utf8": (422, "Save the text as UTF-8 and try again."),
    "encrypted": (422, "Encrypted PDFs are unsupported."),
    "corrupt_pdf": (422, "Choose a valid uncorrupted PDF."),
    "no_readable_text": (422, "Choose a document with readable text. OCR is unavailable."),
    "timeout": (408, "The operation timed out. Check local resources."),
    "memory_limit": (422, "The document exceeded the parser memory budget."),
    "parser_limit": (422, "The document exceeded a parser safety limit."),
    "precondition": (428, "Open the current document before continuing."),
    "stale_document": (412, "Refresh the document before retrying."),
    "cleanup_failed": (503, "Removal is incomplete. Check storage and restart for recovery."),
    "missing": (404, "Refresh the current view."),
    "busy": (409, "Wait for local capacity."),
    "not_cancellable": (409, "Check the operation status."),
    "storage_blocked": (503, "Check local storage and restart if necessary."),
    "inference_unavailable": (503, "Local Gemma 3 1B inference is unavailable. Reading remains available."),
    "invalid_model_output": (500, "The model returned an invalid response. No unverified text was displayed."),
    "operation_failed": (500, "The operation failed. Check local resources."),
    "internal": (500, "The local service could not complete this request."),
}


class Fault(Exception):
    def __init__(self, code):
        self.code = code if code in _MESSAGES else "internal"
        self.status, message = _MESSAGES[self.code]
        self.error = dict(code=self.code, message=message, retryable=self.code == "busy",
                          requestId=str(uuid4()))
        super().__init__(self.code)


class Session:
    def __init__(self, port, *, dev_origin=False):
        self.launch_id = str(uuid4())
        self._token = secrets.token_urlsafe(32)
        self._port = port
        self._host = f"{HOST}:{port}".encode()
        self._origin = b"http://" + self._host
        self._allowed_origins = (self._origin, b"http://127.0.0.1:5173") if dev_origin else (self._origin,)

    def close(self):
        self._token = None

    def bootstrap(self):
        if not self._token:
            raise Fault("unauthorized")
        return {"launchId": self.launch_id, "token": self._token}

    def authorize_public(self, scope):
        """Permit only bundled UI GETs from the exact local application origin."""
        peer, local = scope.get("client"), scope.get("server")
        path = scope.get("path", "")
        if (not peer or peer[0] != HOST or not local or tuple(local[:2]) != (HOST, self._port)
                or scope.get("scheme") != "http" or scope.get("method") != "GET"
                or scope.get("query_string") or not (path == "/" or path.startswith("/assets/"))):
            raise Fault("forbidden")
        headers = {}
        for name, value in scope["headers"]:
            key = name.lower()
            if (key in (b"forwarded", b"x-real-ip", b"via", b"transfer-encoding")
                    or key.startswith(b"x-forwarded-")
                    or key in headers and key in (b"host", b"origin", b"sec-fetch-site", b"content-length")):
                raise Fault("forbidden")
            headers[key] = value
        if (headers.get(b"host") != self._host
                or headers.get(b"origin") not in (None, self._origin)
                or headers.get(b"sec-fetch-site") not in (None, b"none", b"same-origin")
                or headers.get(b"content-length", b"0") not in (b"0", b"")):
            raise Fault("forbidden")
        return ""

    def authorize(self, scope):
        if not self._token:
            raise Fault("unauthorized")
        peer = scope.get("client")
        local = scope.get("server")
        if (not peer or peer[0] != HOST or not local or tuple(local[:2]) != (HOST, self._port)
                or scope["scheme"] != "http" or scope["method"] not in ("GET", "POST", "DELETE")):
            raise Fault("forbidden")
        headers = {}
        for name, value in scope["headers"]:
            key = name.lower()
            if (key in (b"forwarded", b"x-real-ip", b"via") or key.startswith(b"x-forwarded-")
                    or key in headers and key in (b"host", b"origin", b"sec-fetch-site",
                        b"authorization", b"x-learnora-bootstrap", b"content-length",
                        b"content-type", b"transfer-encoding", b"if-match", b"x-confirm-delete")):
                raise Fault("forbidden")
            headers[key] = value
        origin = headers.get(b"origin")
        site = headers.get(b"sec-fetch-site")
        if (headers.get(b"host") != self._host or origin not in (None, *self._allowed_origins)
                or site not in (None, b"same-origin")
                or origin is None and (scope["method"] != "GET" or site is None)):
            raise Fault("forbidden")
        bootstrap = scope["method"] == "POST" and scope["path"] == PREFIX + "/session"
        if bootstrap:
            if site != b"same-origin" or headers.get(b"x-learnora-bootstrap") != b"1":
                raise Fault("forbidden")
        elif not secrets.compare_digest(headers.get(b"authorization", b""),
                                        b"Bearer " + self._token.encode()):
            raise Fault("unauthorized")
        upload = scope["method"] == "POST" and scope["path"] == PREFIX + "/documents"
        question = scope["method"] == "POST" and bool(_QUESTION_PATH.fullmatch(scope["path"]))
        transfer = headers.get(b"transfer-encoding")
        if (scope["query_string"] or b"content-encoding" in headers
                or transfer is not None and (not upload or transfer.lower() != b"chunked"
                                             or b"content-length" in headers)):
            raise Fault("invalid_request")
        length = headers.get(b"content-length", b"0")
        if not length.isdigit() or len(length) > 10:
            raise Fault("invalid_request")
        if upload:
            return "upload"
        if int(length) > JSON_LIMIT:
            raise Fault("too_large")
        if question:
            if not int(length):
                raise Fault("invalid_request")
            media = headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower()
            if media != b"application/json":
                raise Fault("unsupported")
            return "json"
        if int(length):
            raise Fault("invalid_request")
        return ""
