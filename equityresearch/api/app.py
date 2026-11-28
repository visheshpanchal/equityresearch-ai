"""FastAPI application factory."""

from fastapi import FastAPI

from equityresearch import __version__
from equityresearch.api.routers import health


def create_app() -> FastAPI:
    """Builds the FastAPI app."""
    app = FastAPI(title="EquityResearch AI", version=__version__)
    app.include_router(health.router)
    return app


app = create_app()
