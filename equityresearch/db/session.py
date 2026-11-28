"""Async engine and session helpers."""

from collections.abc import AsyncIterator
from functools import cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from equityresearch.config import get_settings


@cache
def get_engine() -> AsyncEngine:
    """Returns the shared async engine."""
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


@cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Returns the shared session factory."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Yields a session; use as a FastAPI dependency."""
    async with get_sessionmaker()() as session:
        yield session
