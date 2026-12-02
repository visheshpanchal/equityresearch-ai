"""`POST /chats/stream`: SSE protocol, memory, validation, failures, real time."""

import asyncio
import itertools
import logging
import time
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from tests.apis.conftest import SSE, LLMScript, iter_sse, post_chat, reply_text


async def test_response_is_an_event_stream(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("hi")
    response = await client.post("/chats/stream", json={"message": "hello"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")


async def test_event_order_start_tokens_end(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("Hello there friend")
    events = await post_chat(client, message="hi")

    kinds = [e.event for e in events]
    assert kinds[0] == "start" and kinds[-1] == "end"
    assert set(kinds[1:-1]) == {"token"}
    assert [e.data for e in events[1:-1]] == ["Hello", " ", "there", " ", "friend"]
    assert reply_text(events) == "Hello there friend"


async def test_new_thread_id_when_omitted(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("a", "b")
    first = await post_chat(client, message="hi")
    second = await post_chat(client, message="hi")

    start, end = first[0].data["thread_id"], first[-1].data["thread_id"]
    assert start == end
    UUID(start)  # valid UUID
    assert second[0].data["thread_id"] != start


async def test_given_thread_id_is_echoed(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("ok")
    thread_id = str(uuid4())
    events = await post_chat(client, message="hi", thread_id=thread_id)
    assert events[0].data == events[-1].data == {"thread_id": thread_id}


async def test_tricky_text_survives_json_encoding(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    text = 'He said "buy"\nthen: ₹1,200 — {"a": 1} \\ done'
    llm.reply(text)
    events = await post_chat(client, message="hi")
    assert reply_text(events) == text


async def test_get_is_not_allowed(client: httpx.AsyncClient) -> None:
    # Not a GET route: it falls through to GET /chats/{chat_id}, and "stream"
    # isn't a UUID.
    assert (await client.get("/chats/stream")).status_code == 422


# === memory per thread ========================================================


async def test_same_thread_remembers_history(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("Nice to meet you.", "Your name is Vishesh.")
    thread_id = str(uuid4())
    await post_chat(client, message="I am Vishesh", thread_id=thread_id)
    await post_chat(client, message="What is my name?", thread_id=thread_id)

    second_call = llm.calls[1]
    assert [type(m) for m in second_call] == [
        SystemMessage,
        HumanMessage,
        AIMessage,
        HumanMessage,
    ]
    assert second_call[1].content == "I am Vishesh"
    assert second_call[2].content == "Nice to meet you."
    assert second_call[3].content == "What is my name?"


async def test_other_thread_starts_empty(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("one", "two")
    await post_chat(client, message="secret: 42", thread_id=str(uuid4()))
    await post_chat(client, message="what was the secret?", thread_id=str(uuid4()))

    assert [type(m) for m in llm.calls[1]] == [SystemMessage, HumanMessage]
    assert all("42" not in str(m.content) for m in llm.calls[1])


# === user context in the system prompt ========================================


async def test_user_context_reaches_system_prompt(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("ok")
    await post_chat(
        client,
        message="hi",
        user_context={
            "user_name": "Vishesh",
            "language": "hindi",
            "timezone": "Asia/Kolkata",
        },
    )
    system = llm.calls[0][0]
    assert isinstance(system, SystemMessage)
    assert "Vishesh" in system.text
    assert "hindi" in system.text
    assert "Current date:" in system.text


# === validation (rejected before streaming starts) ============================


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"message": ""},
        {"message": None},
        {"message": "hi", "thread_id": "not-a-uuid"},
        {"message": "hi", "user_context": "Vishesh"},
        {"message": "hi", "user_context": {"timezone": "Mars/Base"}},
    ],
)
async def test_bad_request_is_422(
    client: httpx.AsyncClient, llm: LLMScript, body: dict[str, Any]
) -> None:
    response = await client.post("/chats/stream", json=body)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/json")
    assert llm.calls == []  # the agent never ran


async def test_bad_timezone_message(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/chats/stream",
        json={"message": "hi", "user_context": {"timezone": "Mars/Base"}},
    )
    assert "unknown timezone 'Mars/Base'" in response.text


# === failures inside the stream ===============================================


async def test_failure_before_first_token(
    client: httpx.AsyncClient, llm: LLMScript, caplog: pytest.LogCaptureFixture
) -> None:
    llm.reply("never sent")
    llm.fail_after = 0
    with caplog.at_level(logging.ERROR):
        events = await post_chat(client, message="hi")

    assert [e.event for e in events] == ["start", "error", "end"]
    assert events[1].data == {"message": "The assistant failed to reply."}
    assert "llm exploded" not in str(events)  # internals are not leaked
    assert "chat stream failed" in caplog.text  # but they are logged


async def test_failure_mid_stream_keeps_sent_tokens(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("one two three")
    llm.fail_after = 3  # after "one", " ", "two"
    events = await post_chat(client, message="hi")

    assert [e.event for e in events] == [
        "start",
        "token",
        "token",
        "token",
        "error",
        "end",
    ]
    assert reply_text(events) == "one two"


async def test_failure_does_not_break_next_request(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    llm.reply("boom")
    llm.fail_after = 0
    await post_chat(client, message="hi")

    llm.fail_after = None
    llm.reply("all good")
    events = await post_chat(client, message="hi again")
    assert reply_text(events) == "all good"


# === real time (real uvicorn server, real socket) =============================


async def _stream_chat(base_url: str, **body: Any) -> tuple[float, list[SSE]]:
    events: list[SSE] = []
    async with httpx.AsyncClient(base_url=base_url, timeout=30) as c:
        sent = time.monotonic()
        async with c.stream("POST", "/chats/stream", json=body) as response:
            assert response.status_code == 200
            async for event in iter_sse(response):
                events.append(event)
    return sent, events


async def test_events_arrive_as_they_are_produced(
    live_server: str, llm: LLMScript
) -> None:
    delay = 0.2
    llm.reply("a b c")  # 5 tokens: a, " ", b, " ", c
    llm.delay = delay

    sent, events = await _stream_chat(live_server, message="hi")
    tokens = [e for e in events if e.event == "token"]
    assert reply_text(events) == "a b c"

    # `start` is sent before the model produces anything.
    assert events[0].event == "start"
    assert events[0].at - sent < delay
    # Tokens are spread out over time: they weren't buffered and sent at once.
    gaps = [b.at - a.at for a, b in itertools.pairwise(tokens)]
    assert all(gap > delay * 0.5 for gap in gaps), gaps
    # The first token arrived long before the stream finished.
    assert events[-1].at - tokens[0].at > delay * (len(tokens) - 1) * 0.7


async def test_concurrent_streams_do_not_block_each_other(
    live_server: str, llm: LLMScript
) -> None:
    delay, n_tokens = 0.2, 5
    llm.reply("x y z", "x y z")
    llm.delay = delay

    started = time.monotonic()
    (_, first), (_, second) = await asyncio.gather(
        _stream_chat(live_server, message="one"),
        _stream_chat(live_server, message="two"),
    )
    elapsed = time.monotonic() - started

    assert reply_text(first) == reply_text(second) == "x y z"
    assert first[0].data["thread_id"] != second[0].data["thread_id"]
    one_stream = delay * n_tokens
    assert elapsed < one_stream * 1.8, f"streams ran one after another ({elapsed:.2f}s)"


# === chat_id ==================================================================


async def _make_chat(client: httpx.AsyncClient) -> dict[str, str]:
    project = (await client.post("/projects", json={"name": "General"})).json()
    body = {
        "id": str(uuid4()),
        "projectId": project["id"],
        "threadId": str(uuid4()),
        "title": "t",
    }
    response = await client.post("/chats", json=body)
    assert response.status_code == 201, response.text
    created: dict[str, str] = response.json()
    return created


async def test_chat_id_uses_the_chats_thread_and_marks_it_used(
    client: httpx.AsyncClient, llm: LLMScript, project_repo: Any
) -> None:
    chat = await _make_chat(client)
    llm.reply("ok")
    events = await post_chat(client, message="hi", chat_id=chat["id"])

    assert events[0].data == {"thread_id": chat["threadId"]}
    assert reply_text(events) == "ok"
    after = (await client.get(f"/chats/{chat['id']}")).json()
    assert after["updatedAt"] > chat["updatedAt"]


async def test_chat_id_with_matching_thread_id(
    client: httpx.AsyncClient, llm: LLMScript, project_repo: Any
) -> None:
    chat = await _make_chat(client)
    llm.reply("ok")
    events = await post_chat(
        client, message="hi", chat_id=chat["id"], thread_id=chat["threadId"]
    )
    assert events[-1] == SSE("end", {"thread_id": chat["threadId"]}, events[-1].at)


async def test_unknown_chat_id_is_an_error_event(
    client: httpx.AsyncClient, llm: LLMScript
) -> None:
    events = await post_chat(client, message="hi", chat_id=str(uuid4()))
    assert [(e.event, e.data) for e in events] == [
        ("error", {"message": "Chat not found."})
    ]
    assert llm.calls == []


async def test_thread_id_of_another_chat_is_an_error_event(
    client: httpx.AsyncClient, llm: LLMScript, project_repo: Any
) -> None:
    chat = await _make_chat(client)
    events = await post_chat(
        client, message="hi", chat_id=chat["id"], thread_id=str(uuid4())
    )
    assert [e.event for e in events] == ["error"]
    assert llm.calls == []
