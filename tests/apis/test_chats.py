"""`/chats`: CRUD with client-chosen ids, and messages read back from memory."""

from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from tests.apis.conftest import LLMScript, post_chat
from tests.apis.fakes import FakeChatRepository, FakeProjectRepository


@pytest.fixture
async def project_id(
    client: httpx.AsyncClient, project_repo: FakeProjectRepository
) -> str:
    response = await client.post("/projects", json={"name": "General"})
    assert response.status_code == 201
    pid: str = response.json()["id"]
    return pid


def _body(project_id: str, **overrides: Any) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "projectId": project_id,
        "threadId": str(uuid4()),
        "title": "Apple results",
        **overrides,
    }


async def _create(
    client: httpx.AsyncClient, project_id: str, **kw: Any
) -> dict[str, str]:
    response = await client.post("/chats", json=_body(project_id, **kw))
    assert response.status_code == 201, response.text
    created: dict[str, str] = response.json()
    return created


# === create ===================================================================


async def test_create_keeps_client_ids_and_frontend_shape(
    client: httpx.AsyncClient, project_id: str, chat_repo: FakeChatRepository
) -> None:
    body = _body(project_id, title="  Apple results  ")
    response = await client.post("/chats", json=body)
    assert response.status_code == 201
    out = response.json()
    assert set(out) == {
        "id",
        "projectId",
        "threadId",
        "title",
        "createdAt",
        "updatedAt",
    }
    assert out["id"] == body["id"]
    assert out["threadId"] == body["threadId"]
    assert out["projectId"] == project_id
    assert out["title"] == "Apple results"
    assert UUID(body["id"]) in chat_repo.rows


async def test_create_in_unknown_project_is_404(
    client: httpx.AsyncClient, project_repo: FakeProjectRepository
) -> None:
    response = await client.post("/chats", json=_body(str(uuid4())))
    assert response.status_code == 404
    assert response.json() == {"detail": "Project not found"}


async def test_create_with_taken_id_is_409(
    client: httpx.AsyncClient, project_id: str
) -> None:
    first = await _create(client, project_id)
    response = await client.post("/chats", json=_body(project_id, id=first["id"]))
    assert response.status_code == 409


async def test_create_with_taken_thread_is_409(
    client: httpx.AsyncClient, project_id: str
) -> None:
    first = await _create(client, project_id)
    response = await client.post(
        "/chats", json=_body(project_id, threadId=first["threadId"])
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": " "},
        {"title": "x" * 201},
        {"id": "nope"},
        {"threadId": None},
    ],
)
async def test_create_rejects_bad_bodies(
    client: httpx.AsyncClient,
    project_id: str,
    chat_repo: FakeChatRepository,
    overrides: dict[str, Any],
) -> None:
    response = await client.post("/chats", json=_body(project_id, **overrides))
    assert response.status_code == 422
    assert chat_repo.rows == {}


# === read / rename / delete ===================================================


async def test_list_is_most_recently_used_first(
    client: httpx.AsyncClient, project_id: str
) -> None:
    assert (await client.get("/chats")).json() == []
    old = await _create(client, project_id, title="old")
    await _create(client, project_id, title="new")
    await client.patch(f"/chats/{old['id']}", json={"title": "old, renamed"})

    titles = [c["title"] for c in (await client.get("/chats")).json()]
    assert titles == ["old, renamed", "new"]


async def test_get_and_rename(client: httpx.AsyncClient, project_id: str) -> None:
    created = await _create(client, project_id)
    assert (await client.get(f"/chats/{created['id']}")).json() == created

    response = await client.patch(f"/chats/{created['id']}", json={"title": " Q3 "})
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Q3"
    assert body["threadId"] == created["threadId"]
    assert body["updatedAt"] > created["updatedAt"]


async def test_rename_rejects_blank(client: httpx.AsyncClient, project_id: str) -> None:
    created = await _create(client, project_id)
    response = await client.patch(f"/chats/{created['id']}", json={"title": ""})
    assert response.status_code == 422


async def test_delete_removes_chat_and_memory(
    app: FastAPI,
    client: httpx.AsyncClient,
    project_id: str,
    chat_repo: FakeChatRepository,
    llm: LLMScript,
) -> None:
    created = await _create(client, project_id)
    llm.reply("ok")
    await post_chat(client, message="hi", chat_id=created["id"])
    config = {"configurable": {"thread_id": created["threadId"]}}
    assert await app.state.checkpointer.aget_tuple(config) is not None

    response = await client.delete(f"/chats/{created['id']}")
    assert response.status_code == 204
    assert chat_repo.rows == {}
    assert await app.state.checkpointer.aget_tuple(config) is None


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"title": "x"}),
        ("DELETE", "", None),
        ("GET", "/messages", None),
    ],
)
async def test_unknown_chat_is_404(
    client: httpx.AsyncClient, method: str, suffix: str, body: dict[str, str] | None
) -> None:
    response = await client.request(method, f"/chats/{uuid4()}{suffix}", json=body)
    assert response.status_code == 404
    assert response.json() == {"detail": "Chat not found"}


# === messages =================================================================


async def test_new_chat_has_no_messages(
    client: httpx.AsyncClient, project_id: str
) -> None:
    created = await _create(client, project_id)
    response = await client.get(f"/chats/{created['id']}/messages")
    assert response.status_code == 200
    assert response.json() == []


async def test_messages_come_back_in_order(
    client: httpx.AsyncClient, project_id: str, llm: LLMScript
) -> None:
    created = await _create(client, project_id)
    llm.reply("Hello Vishesh.", "Your name is Vishesh.")
    ids = {"chat_id": created["id"], "thread_id": created["threadId"]}
    await post_chat(client, message="I am Vishesh", **ids)
    await post_chat(client, message="What is my name?", **ids)

    messages = (await client.get(f"/chats/{created['id']}/messages")).json()
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "I am Vishesh"),
        ("assistant", "Hello Vishesh."),
        ("user", "What is my name?"),
        ("assistant", "Your name is Vishesh."),
    ]
    assert all(set(m) == {"id", "role", "content"} for m in messages)
    assert len({m["id"] for m in messages}) == 4
