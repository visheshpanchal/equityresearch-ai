"""`/projects`: CRUD and camelCase field names shared with the frontend."""

from datetime import datetime
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from tests.apis.conftest import LLMScript, post_chat
from tests.apis.fakes import FakeChatRepository, FakeProjectRepository


@pytest.fixture
def repo(project_repo: FakeProjectRepository) -> FakeProjectRepository:
    return project_repo


async def _create(client: httpx.AsyncClient, name: str) -> dict[str, str]:
    response = await client.post("/projects", json={"name": name})
    assert response.status_code == 201, response.text
    body: dict[str, str] = response.json()
    return body


async def test_create_returns_frontend_shape(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    body = await _create(client, "Semiconductors")

    # Same keys as the frontend `Project` type (plus updatedAt).
    assert set(body) == {"id", "name", "createdAt", "updatedAt"}
    assert body["name"] == "Semiconductors"
    UUID(body["id"])
    datetime.fromisoformat(body["createdAt"])
    assert UUID(body["id"]) in repo.rows


async def test_create_trims_name(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    body = await _create(client, "  US Banks  ")
    assert body["name"] == "US Banks"


@pytest.mark.parametrize("name", ["", "   ", "x" * 121])
async def test_create_rejects_bad_names(
    client: httpx.AsyncClient, repo: FakeProjectRepository, name: str
) -> None:
    response = await client.post("/projects", json={"name": name})
    assert response.status_code == 422
    assert repo.rows == {}


async def test_create_requires_name(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    response = await client.post("/projects", json={})
    assert response.status_code == 422


async def test_list_is_oldest_first(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    assert (await client.get("/projects")).json() == []
    await _create(client, "General")
    await _create(client, "Semiconductors")

    response = await client.get("/projects")
    assert response.status_code == 200
    assert [p["name"] for p in response.json()] == ["General", "Semiconductors"]


async def test_get_one(client: httpx.AsyncClient, repo: FakeProjectRepository) -> None:
    created = await _create(client, "General")
    response = await client.get(f"/projects/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


async def test_rename(client: httpx.AsyncClient, repo: FakeProjectRepository) -> None:
    created = await _create(client, "General")
    response = await client.patch(
        f"/projects/{created['id']}", json={"name": " Mega-cap tech "}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["id"]
    assert body["name"] == "Mega-cap tech"
    assert body["createdAt"] == created["createdAt"]
    assert body["updatedAt"] > created["updatedAt"]


async def test_rename_rejects_blank(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    created = await _create(client, "General")
    response = await client.patch(f"/projects/{created['id']}", json={"name": " "})
    assert response.status_code == 422
    assert repo.rows[UUID(created["id"])].name == "General"


async def test_delete(client: httpx.AsyncClient, repo: FakeProjectRepository) -> None:
    created = await _create(client, "General")
    response = await client.delete(f"/projects/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert repo.rows == {}
    assert (await client.get(f"/projects/{created['id']}")).status_code == 404


@pytest.mark.parametrize(
    ("method", "body"), [("GET", None), ("PATCH", {"name": "x"}), ("DELETE", None)]
)
async def test_unknown_project_is_404(
    client: httpx.AsyncClient,
    repo: FakeProjectRepository,
    method: str,
    body: dict[str, str] | None,
) -> None:
    response = await client.request(method, f"/projects/{uuid4()}", json=body)
    assert response.status_code == 404
    assert response.json() == {"detail": "Project not found"}


async def test_invalid_id_is_422(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    assert (await client.get("/projects/not-a-uuid")).status_code == 422


# === client-chosen ids ========================================================


async def test_create_uses_client_id(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    project_id = str(uuid4())
    response = await client.post("/projects", json={"id": project_id, "name": "Banks"})
    assert response.status_code == 201, response.text
    assert response.json()["id"] == project_id
    assert UUID(project_id) in repo.rows


async def test_create_with_taken_id_is_409(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    project_id = str(uuid4())
    await client.post("/projects", json={"id": project_id, "name": "Banks"})
    response = await client.post("/projects", json={"id": project_id, "name": "Other"})
    assert response.status_code == 409
    assert repo.rows[UUID(project_id)].name == "Banks"


async def test_create_rejects_non_uuid_id(
    client: httpx.AsyncClient, repo: FakeProjectRepository
) -> None:
    response = await client.post("/projects", json={"id": "abc", "name": "Banks"})
    assert response.status_code == 422


async def test_delete_removes_chats_and_their_memory(
    app: FastAPI,
    client: httpx.AsyncClient,
    repo: FakeProjectRepository,
    chat_repo: FakeChatRepository,
    llm: LLMScript,
) -> None:
    keep = await _create(client, "Keep")
    drop = await _create(client, "Drop")
    threads = {}
    for project in (keep, drop):
        chat_id, thread_id = str(uuid4()), str(uuid4())
        body = {
            "id": chat_id,
            "projectId": project["id"],
            "threadId": thread_id,
            "title": "t",
        }
        assert (await client.post("/chats", json=body)).status_code == 201
        llm.reply("ok")
        await post_chat(client, message="hi", chat_id=chat_id, thread_id=thread_id)
        threads[project["id"]] = thread_id

    assert (await client.delete(f"/projects/{drop['id']}")).status_code == 204

    assert [str(c.project_id) for c in chat_repo.rows.values()] == [keep["id"]]
    saver = app.state.checkpointer
    assert await saver.aget_tuple(_config(threads[drop["id"]])) is None
    assert await saver.aget_tuple(_config(threads[keep["id"]])) is not None


def _config(thread_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": thread_id}}
