import pytest
from sqlalchemy import text

from equityresearch.db import get_engine
from equityresearch.vectorstore import get_qdrant_client

pytestmark = pytest.mark.integration


async def test_postgres() -> None:
    async with get_engine().connect() as conn:
        assert (await conn.execute(text("SELECT 1"))).scalar() == 1


async def test_qdrant() -> None:
    await get_qdrant_client().get_collections()
