"""Run with the project venv: python -B -m backend.app.main"""
import asyncio
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .documents.routes import router as documents
from .operations import Operations
from .session import HOST, PORT, PREFIX, Fault, Session
from .storage import repository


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
    state.session = Session(state.port)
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


def create_app(port=PORT):
    app = FastAPI(lifespan=_lifespan, docs_url=None, redoc_url=None, openapi_url=None,
                  redirect_slashes=False)
    app.state.port = port

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        state = app.state
        try:
            upload = state.session.authorize(request.scope)
            if not upload:
                async with asyncio.timeout(2):
                    async for chunk in request.stream():
                        if chunk:
                            raise Fault("invalid_request")
            if request.scope["path"] != PREFIX + "/session":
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
        mode = {"checking": "starting", "ready": "limited", "blocked": "blocked"}[storage]
        reasons = ["inference_unavailable"]
        if storage != "ready":
            reasons.append("storage_" + storage)
        return dict(mode=mode, storage=storage, inference="unavailable", reasons=reasons)

    @app.get(PREFIX + "/operations/{opId}")
    def status(opId: str):
        return app.state.ops.status(opId)

    @app.post(PREFIX + "/operations/{opId}/cancel")
    def cancel(opId: str):
        operation = app.state.ops.cancel(opId)
        code = 200 if operation["state"] == "cancelled" else 202
        return JSONResponse(operation, status_code=code)

    app.include_router(documents, prefix=PREFIX)
    return app


def server(port=PORT):
    config = uvicorn.Config(create_app(port), host=HOST, port=port, workers=1,
                            proxy_headers=False, access_log=False, log_config=None,
                            log_level="critical", server_header=False, ws="none", http="h11")
    return uvicorn.Server(config)


if __name__ == "__main__":
    server().run()
