"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from equityresearch import __version__
from equityresearch.api.routers import  chats, health, projects
from equityresearch.memory import open_checkpointer
from equityresearch.api.prechecks import setup

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Opens the Postgres conversation memory for the app's lifetime."""
    async with open_checkpointer() as checkpointer:
        app.state.checkpointer = checkpointer
        yield


def create_app() -> FastAPI:
    """Builds the FastAPI app."""
    setup()

    app = FastAPI(title="EquityResearch AI", version=__version__, lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(chats.router)
    app.include_router(projects.router)
    return app


app = create_app()
