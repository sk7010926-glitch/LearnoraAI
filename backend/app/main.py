"""Run with the project venv: python -B -m backend.app.main"""
import asyncio
import os
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .documents.routes import router as documents
from .inference import ollama
from .operations import Operations
from .session import HOST, PORT, PREFIX, Fault, Session
from .storage import repository
from .study.routes import router as study


def _error(fault):
    return JSONResponse({"error": fault.error}, status_code=fault.status)


def _storage_available():
    try:
        return repository.storage_available()
    except Exception:
        return False


def _current(document_id, version):
    return repository.read(document_id).document.version == version


async def _maintain(state):
    try:
        await asyncio.to_thread(repository.startup)
        state.ops.storage(True)
        state.storage = "ready"
    except Exception:
        state.storage = "blocked"
    while True:
        await asyncio.sleep(1)
        state.ops.purge()


@asynccontextmanager
async def _lifespan(app):
    state = app.state
    state.session = Session(state.port, dev_origin=state.dev_origin)
    state.ops = Operations(state.session.launch_id, current=_current)
    state.storage = "checking"
    maintenance = asyncio.create_task(_maintain(state))
    try:
        yield
    finally:
        state.session.close()
        maintenance.cancel()
        await asyncio.gather(maintenance, return_exceptions=True)
        await asyncio.to_thread(state.ops.close)


def create_app(port=PORT, *, dev_origin=False, serve_frontend=False):
    app = FastAPI(lifespan=_lifespan, docs_url=None, redoc_url=None, openapi_url=None,
                  redirect_slashes=False)
    app.state.port = port
    app.state.dev_origin = dev_origin
    app.state.serve_frontend = serve_frontend

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        state = app.state
        try:
            path = request.scope["path"]
            public = state.serve_frontend and (path == "/" or path.startswith("/assets/"))
            body_mode = state.session.authorize_public(request.scope) if public else state.session.authorize(request.scope)
            if not body_mode:
                async with asyncio.timeout(2):
                    async for chunk in request.stream():
                        if chunk:
                            raise Fault("invalid_request")
            if not public and request.scope["path"] != PREFIX + "/session":
                if state.storage == "ready" and not await asyncio.to_thread(_storage_available):
                    state.ops.storage(False)
                    state.storage = "blocked"
                if state.storage != "ready" and request.scope["path"] != PREFIX + "/readiness":
                    raise Fault("storage_blocked")
            response = await call_next(request)
        except Fault as fault:
            response = _error(fault)
        except Exception:
            response = _error(Fault("internal"))
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if state.serve_frontend:
            response.headers["Content-Security-Policy"] = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
            response.headers["X-Learnora-App"] = "1"
        return response

    @app.exception_handler(404)
    @app.exception_handler(405)
    async def missing(request, exc):
        return _error(Fault("missing"))

    @app.post(PREFIX + "/session")
    async def bootstrap():
        return app.state.session.bootstrap()

    @app.get(PREFIX + "/readiness")
    async def readiness():
        storage = app.state.storage
        inference = "ready" if await asyncio.to_thread(ollama.check_readiness) else "unavailable"
        if storage == "checking":
            mode = "starting"
        elif storage == "blocked":
            mode = "blocked"
        elif inference == "ready":
            mode = "ready"
        else:
            mode = "limited"
        reasons = []
        if storage != "ready":
            reasons.append("storage_" + storage)
        if inference != "ready":
            reasons.append("inference_unavailable")
        return dict(mode=mode, storage=storage, inference=inference, reasons=reasons)

    @app.get(PREFIX + "/operations/{opId}")
    def status(opId: str):
        return app.state.ops.status(opId)

    @app.post(PREFIX + "/operations/{opId}/cancel")
    def cancel(opId: str):
        operation = app.state.ops.cancel(opId)
        code = 200 if operation["state"] == "cancelled" else 202
        return JSONResponse(operation, status_code=code)

    app.include_router(documents, prefix=PREFIX)
    app.include_router(study, prefix=PREFIX)
    if serve_frontend:
        frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
        app.mount("/", StaticFiles(directory=frontend, html=True, check_dir=True), name="frontend")
    return app


def server(port=PORT, *, dev_origin=False, serve_frontend=False):
    config = uvicorn.Config(create_app(port, dev_origin=dev_origin, serve_frontend=serve_frontend), host=HOST, port=port, workers=1,
                            proxy_headers=False, access_log=False, log_config=None,
                            log_level="critical", server_header=False, ws="none", http="h11")
    return uvicorn.Server(config)


if __name__ == "__main__":
    if len(sys.argv) > 2 or len(sys.argv) == 2 and sys.argv[1] != "--production":
        raise SystemExit("Use --production for the bundled application")
    production = len(sys.argv) == 2
    instance = server(dev_origin=not production and os.environ.get("LEARNORA_DEV_ORIGIN") == "1", serve_frontend=production)
    if production:
        def stop_on_stdin():
            for line in sys.stdin:
                if line.strip() == "stop":
                    instance.should_exit = True
                    break
        threading.Thread(target=stop_on_stdin, daemon=True).start()
    instance.run()
