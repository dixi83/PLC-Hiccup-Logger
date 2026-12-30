"""FastAPI application construction."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    application = FastAPI(
        title="Siemens S7 Logger",
        version="0.1.0",
        description="Internal read-only Siemens S7 data logger.",
    )

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
