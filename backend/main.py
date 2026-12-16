"""Backend entry point. From the repository root: uvicorn backend.main:app --reload"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.api.chats import router as chats_router
from backend.api.connections import router as connections_router
from backend.api.datasets import router as datasets_router
from backend.api.engines import router as engines_router
from backend.api.health import router as health_router
from backend.api.models import router as models_router
from backend.api.reports import router as reports_router
from backend.api.runs import router as runs_router
from backend.api.sessions import router as sessions_router
from backend.api.sources import router as sources_router
from backend.api.stream import router as stream_router
from backend.data import api_poller, folder_watcher, stream
from backend.studio.api import router as studio_router

# The Vite dev and preview servers, under both spellings.
ORIGINS = [f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 4173)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    folder_watcher.restore()
    api_poller.restore()
    following = asyncio.create_task(stream.follow())
    yield
    following.cancel()
    folder_watcher.stop_all()
    api_poller.stop_all()


app = FastAPI(title="Prism", lifespan=lifespan)


@app.middleware("http")
async def refuse_other_sites(request: Request, call_next):
    # A browser names the sending page on every cross-site POST. Tools such as curl send no Origin.
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin not in (None, *ORIGINS):
        return JSONResponse(
            {"detail": "Requests from other websites are refused."}, status_code=403
        )
    return await call_next(request)


app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["*"], allow_headers=["*"])
# A hostile site can point its own domain at this machine; only these names are answered.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.include_router(health_router)
app.include_router(engines_router)
app.include_router(datasets_router)
app.include_router(connections_router)
app.include_router(sessions_router)
app.include_router(reports_router)
app.include_router(chats_router)
app.include_router(models_router)
app.include_router(runs_router)
app.include_router(sources_router)
app.include_router(stream_router)
app.include_router(studio_router)
