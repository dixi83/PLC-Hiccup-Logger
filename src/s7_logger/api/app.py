"""FastAPI application construction."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from s7_logger.config import ApplicationSettings, load_settings


def create_app(settings: ApplicationSettings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = settings or load_settings()
        yield

    application = FastAPI(
        title="Siemens S7 Logger",
        version="0.1.0",
        description="Internal read-only Siemens S7 data logger.",
        lifespan=lifespan,
    )

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
