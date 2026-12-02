from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4
import logging

from fastapi import APIRouter
from fastapi import HTTPException, Response, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field
from pydantic import StringConstraints

from equityresearch.agents.chat import call_agent
from equityresearch.agents.chat import chat_history
from equityresearch.api.deps import ChatRepoDep, CheckpointerDep
from equityresearch.api.deps import ProjectRepoDep
from equityresearch.api.schemas import CamelModel
from equityresearch.db.models import Chat
from equityresearch.db.models.chat import CHAT_TITLE_MAX
from equityresearch.models import UserContext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chats", tags=["chats"])

ChatTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=CHAT_TITLE_MAX),
]


class ChatCreate(CamelModel):
    """Body for creating a chat. The client generates both UUIDs."""

    id: UUID
    project_id: UUID
    thread_id: UUID
    title: ChatTitle


class ChatUpdate(CamelModel):
    """Body for renaming a chat."""

    title: ChatTitle


class ChatOut(CamelModel):
    """A chat as the frontend sees it."""

    id: UUID
    project_id: UUID
    thread_id: UUID
    title: str
    created_at: datetime = Field(description="Serialised as `createdAt`.")
    updated_at: datetime = Field(description="Serialised as `updatedAt`.")


class MessageOut(CamelModel):
    """One turn of a chat's conversation."""

    id: str
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """One user message."""

    message: str = Field(min_length=1)
    chat_id: UUID | None = Field(
        default=None,
        description="Chat this message belongs to; its thread is used and it is "
                    "marked as just used.",
    )
    thread_id: UUID | None = Field(
        default=None,
        description="Conversation to continue. Optional with `chat_id` (must match "
                    "the chat's thread); without either a new one is started.",
    )
    user_context: UserContext = Field(default_factory=UserContext)


async def _get_or_404(repo: ChatRepoDep, chat_id: UUID) -> Chat:
    chat = await repo.get(chat_id)
    if chat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return chat


@router.get("")
async def list_chats(repo: ChatRepoDep) -> list[ChatOut]:
    """Lists all chats, most recently used first."""
    return [ChatOut.model_validate(c) for c in await repo.list_all()]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_chat(
        body: ChatCreate, repo: ChatRepoDep, projects: ProjectRepoDep
) -> ChatOut:
    """Creates a chat in a project."""
    if await projects.get(body.project_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if await repo.get(body.id) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A chat with this id already exists"
        )
    if await repo.get_by_thread(body.thread_id) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This thread already belongs to a chat"
        )
    chat = await repo.create(body.id, body.project_id, body.thread_id, body.title)
    return ChatOut.model_validate(chat)


@router.get("/{chat_id}")
async def get_chat(chat_id: UUID, repo: ChatRepoDep) -> ChatOut:
    """Returns one chat."""
    return ChatOut.model_validate(await _get_or_404(repo, chat_id))


@router.patch("/{chat_id}")
async def rename_chat(chat_id: UUID, body: ChatUpdate, repo: ChatRepoDep) -> ChatOut:
    """Renames a chat."""
    chat = await _get_or_404(repo, chat_id)
    return ChatOut.model_validate(await repo.rename(chat, body.title))


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(
        chat_id: UUID, repo: ChatRepoDep, checkpointer: CheckpointerDep
) -> Response:
    """Deletes a chat and its conversation memory."""
    chat = await _get_or_404(repo, chat_id)
    thread_id = chat.thread_id
    await repo.delete(chat)
    await checkpointer.adelete_thread(str(thread_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{chat_id}/messages")
async def list_messages(
        chat_id: UUID, repo: ChatRepoDep, checkpointer: CheckpointerDep
) -> list[MessageOut]:
    """Returns the chat's conversation, oldest first, read from the checkpointer."""
    chat = await _get_or_404(repo, chat_id)
    history = await chat_history(chat.thread_id, checkpointer)
    return [MessageOut(id=m.id, role=m.role, content=m.content) for m in history]


@router.post("/stream", response_class=EventSourceResponse)
async def chat_stream(
        body: ChatRequest, checkpointer: CheckpointerDep, chats: ChatRepoDep
) -> AsyncIterator[ServerSentEvent]:
    """Streams the assistant's reply to one message.

    A bad `chat_id` (unknown, or its thread differs from `thread_id`) yields one
    `error` event and nothing else.
    """
    thread_id = body.thread_id or uuid4()
    if body.chat_id is not None:
        chat = await chats.get(body.chat_id)
        if chat is None:
            yield ServerSentEvent(event="error", data={"message": "Chat not found."})
            return
        if body.thread_id is not None and body.thread_id != chat.thread_id:
            yield ServerSentEvent(
                event="error",
                data={"message": "thread_id does not belong to this chat."},
            )
            return
        thread_id = chat.thread_id
        await chats.touch(chat)
    ids = {"thread_id": str(thread_id)}
    yield ServerSentEvent(event="start", data=ids)
    try:
        async for text in call_agent(
                body.message, thread_id, checkpointer, body.user_context
        ):
            yield ServerSentEvent(event="token", data=text)
    except Exception:
        logger.exception("chat stream failed (thread %s)", thread_id)
        yield ServerSentEvent(
            event="error", data={"message": "The assistant failed to reply."}
        )
    yield ServerSentEvent(event="end", data=ids)
