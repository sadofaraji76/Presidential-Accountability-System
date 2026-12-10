"""FastAPI entry point for the PAS modular monolith."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.v1 import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.step3.api import router as step3_router

import app.models  # noqa: F401 — register ORM tables with Base.metadata


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_init_db:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, version=__version__, debug=settings.debug, lifespan=lifespan)
app.include_router(api_router)
app.include_router(step3_router, prefix="/api/v1/step3")


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {
        "system": "Presidential Accountability System",
        "api": "/api/v1",
    }
