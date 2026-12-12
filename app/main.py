"""FastAPI entry point for the PAS modular monolith."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.v1 import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.step3.api import router as step3_router

import app.models  # noqa: F401 — register ORM tables with Base.metadata

STATIC_DIR = Path(__file__).resolve().parent / "static"


def configure_cors(application: FastAPI, origins: list[str]) -> None:
    """Attach cross-origin support only when explicit origins are configured.

    The reporting console may be hosted on a different origin than the API
    (for example a static GitHub Pages deployment). Browsers block such
    calls unless the API answers with CORS headers. Origins are opt-in via
    PAS_CORS_ORIGINS; the production settings validator already rejects a
    wildcard, and an empty list keeps the API same-origin only.
    """
    if not origins:
        return
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_init_db:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, version=__version__, debug=settings.debug, lifespan=lifespan)
configure_cors(app, settings.cors_origins)
app.include_router(api_router)
app.include_router(step3_router, prefix="/api/v1/step3")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {
        "system": "Presidential Accountability System",
        "api": "/api/v1",
    }
