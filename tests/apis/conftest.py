"""Fixtures for API tests.

- `llm`: a scripted fake chat model patched into the chat agent. Tests queue
  replies and can add a per-token delay or make it fail after N tokens.
- `app`: the real FastAPI app, with Postgres memory swapped for LangGraph's
  in-memory checkpointer, so no database is needed.
- `client`: in-process httpx client. Fast, but httpx buffers the whole
  response, so it can't show *when* events arrive.
- `live_server`: the same app served by a real uvicorn on a free local port,
  for tests that check events arrive in real time.
"""

import asyncio
import json
import re
import socket
import threading
import time
from collections import deque
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

import equityresearch.agents.chat as chat_agent
from equityresearch.api.app import create_app
from equityresearch.api.deps import get_chat_repository, get_project_repository
from tests.apis.fakes import Clock, FakeChatRepository, FakeProjectRepository

# --- fake LLM -----------------------------------------------------------------


@dataclass
class LLMScript:
    """Controls the fake model: queued replies, delay, failure, call log."""

    replies: deque[str] = field(default_factory=deque)
    delay: float = 0.0
    fail_after: int | None = None
    calls: list[list[BaseMessage]] = field(default_factory=list)

    def reply(self, *texts: str) -> "LLMScript":
        self.replies.extend(texts)
        return self

    def take(self, messages: list[BaseMessage]) -> list[str]:
        self.calls.append(list(messages))
        assert self.replies, "model called more times than replies were queued"
        return [t for t in re.split(r"(\s)", self.replies.popleft()) if t]


class ScriptedChatModel(BaseChatModel):
    """Streams queued replies token by token (words and whitespace)."""

    script: Any

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        tokens = self.script.take(messages)
        if self.script.fail_after is not None:
            raise RuntimeError("llm exploded")
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content="".join(tokens)))]
        )

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        tokens = self.script.take(messages)
        for i, token in enumerate(tokens):
            if self.script.fail_after is not None and i == self.script.fail_after:
                raise RuntimeError("llm exploded")
            if self.script.delay:
                await asyncio.sleep(self.script.delay)
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=token))
            if run_manager:
                await run_manager.on_llm_new_token(token, chunk=chunk)
            yield chunk
        if self.script.fail_after is not None and self.script.fail_after >= len(tokens):
            raise RuntimeError("llm exploded")


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> LLMScript:
    script = LLMScript()
    monkeypatch.setattr(
        chat_agent, "get_chat_model", lambda **_: ScriptedChatModel(script=script)
    )
    return script


# --- app and clients ----------------------------------------------------------


@pytest.fixture
def app() -> FastAPI:
    application = create_app()

    @asynccontextmanager
    async def in_memory_lifespan(a: FastAPI) -> AsyncIterator[None]:
        a.state.checkpointer = InMemorySaver()
        yield

    application.router.lifespan_context = in_memory_lifespan
    return application


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture(autouse=True)
def chat_repo(app: FastAPI, clock: Clock) -> FakeChatRepository:
    """In-memory chats for every API test, so none of them needs Postgres."""
    fake = FakeChatRepository(clock)
    app.dependency_overrides[get_chat_repository] = lambda: fake
    return fake


@pytest.fixture
def project_repo(
    app: FastAPI, clock: Clock, chat_repo: FakeChatRepository
) -> FakeProjectRepository:
    """In-memory projects; deleting one also deletes its chats in `chat_repo`."""
    fake = FakeProjectRepository(clock, chat_repo)
    app.dependency_overrides[get_project_repository] = lambda: fake
    return fake


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


@pytest.fixture
def live_server(app: FastAPI) -> Iterator[str]:
    """Runs the app on a real uvicorn server; yields its base URL."""
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "uvicorn did not start"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


# --- SSE helpers --------------------------------------------------------------


@dataclass
class SSE:
    """One parsed server-sent event."""

    event: str
    data: Any
    at: float = 0.0  # time.monotonic() when it was received (streaming only)


def _parse_block(lines: list[str]) -> SSE | None:
    event, data = "message", []
    for line in lines:
        if not line or line.startswith(":"):
            continue
        name, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if name == "event":
            event = value
        elif name == "data":
            data.append(value)
    if not data:
        return None
    return SSE(event, json.loads("\n".join(data)))


def parse_sse(text: str) -> list[SSE]:
    """Parses a complete `text/event-stream` body."""
    events = []
    for block in re.split(r"\r?\n\r?\n", text):
        parsed = _parse_block(block.splitlines())
        if parsed:
            events.append(parsed)
    return events


async def iter_sse(response: httpx.Response) -> AsyncIterator[SSE]:
    """Yields events as they arrive on a streaming response."""
    lines: list[str] = []
    async for line in response.aiter_lines():
        if line:
            lines.append(line)
            continue
        parsed = _parse_block(lines)
        lines = []
        if parsed:
            parsed.at = time.monotonic()
            yield parsed


async def post_chat(client: httpx.AsyncClient, **body: Any) -> list[SSE]:
    """POSTs to /chats/stream and returns all events (asserts HTTP 200)."""
    response = await client.post("/chats/stream", json=body)
    assert response.status_code == 200, response.text
    return parse_sse(response.text)


def reply_text(events: list[SSE]) -> str:
    return "".join(e.data for e in events if e.event == "token")
