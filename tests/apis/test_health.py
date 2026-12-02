from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import FastAPI

from equityresearch.db.session import get_session
from equityresearch.vectorstore import get_qdrant_client


class _Session:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def execute(self, *_: Any) -> None:
        if self.fail:
            raise ConnectionError("postgres down")


class _Qdrant:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def get_collections(self) -> list[str]:
        if self.fail:
            raise TimeoutError("qdrant down")
        return []


def _override(app: FastAPI, *, pg_fail: bool = False, qd_fail: bool = False) -> None:
    async def session() -> AsyncIterator[_Session]:
        yield _Session(pg_fail)

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_qdrant_client] = lambda: _Qdrant(qd_fail)


async def test_live(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_all_ok(app: FastAPI, client: httpx.AsyncClient) -> None:
    _override(app)
    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"postgres": "ok", "qdrant": "ok"}


async def test_ready_reports_each_failure(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    _override(app, pg_fail=True)
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "postgres": "error: ConnectionError",
        "qdrant": "ok",
    }

    _override(app, qd_fail=True)
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["qdrant"] == "error: TimeoutError"
