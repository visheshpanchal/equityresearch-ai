from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.engine import make_url

from equityresearch.config import get_settings


def checkpointer_conninfo(database_url: str | None = None) -> str:
    """Convert database_url to Postgres connection info.
    """
    url = make_url(database_url or get_settings().database_url)
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


@asynccontextmanager
async def open_checkpointer(
    database_url: str | None = None, max_size: int = 10
) -> AsyncIterator[AsyncPostgresSaver]:
    """Opens a pooled Postgres checkpointer and makes sure its tables exist.

    Args:
        database_url: Overrides `DATABASE_URL` (SQLAlchemy or plain form).
        max_size: Maximum pooled connections.

    Yields:
        A ready `AsyncPostgresSaver`; the pool closes on exit.
    """
    # Settings required by AsyncPostgresSaver when given a pool.
    kwargs: dict[str, Any] = {
        "autocommit": True,
        "prepare_threshold": 0,
        "row_factory": dict_row,
    }
    async with AsyncConnectionPool(
        checkpointer_conninfo(database_url),
        max_size=max_size,
        kwargs=kwargs,
        open=False,
    ) as pool:
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        yield saver


def thread_config(thread_id: UUID) -> RunnableConfig:
    """LangGraph config that binds a run to one conversation."""
    return {"configurable": {"thread_id": str(thread_id)}}
