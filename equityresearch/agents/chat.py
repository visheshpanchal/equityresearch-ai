"""General chat agent with per-conversation memory."""

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from deepagents import create_deep_agent
from langchain_core.messages import AIMessageChunk
from langgraph.checkpoint.base import BaseCheckpointSaver
from langfuse import propagate_attributes

from equityresearch.llm.chat import get_chat_model
from equityresearch.memory import HistoryMessage, thread_config, visible_turns
from equityresearch.models import UserContext
from equityresearch.prompts.library import prompt_library

CHAT_PROMPT = "chat-system"


def _build_agent(
        checkpointer: BaseCheckpointSaver[Any], user_context: UserContext | None = None
) -> Any:
    return create_deep_agent(
        model=get_chat_model(),
        system_prompt=_system_prompt(user_context or UserContext()),
        checkpointer=checkpointer,
    )


def _system_prompt(context: UserContext) -> str:
    now = datetime.now(ZoneInfo(context.timezone) if context.timezone else None)
    variables: dict[str, object] = {
        "date": now.date().isoformat(),
        "weekday": now.strftime("%A"),
        "time": now.strftime("%H:%M"),
        **context.model_dump(exclude_none=True),
    }
    return prompt_library().render(CHAT_PROMPT, variables=variables)


async def call_agent(
        message: str,
        thread_id: UUID,
        checkpointer: BaseCheckpointSaver[Any],
        user_context: UserContext | None = None,
) -> AsyncIterator[str]:
    """Sends one user message and streams the reply as text chunks.

    We will store history via langchain checkpointer.

    Args:
        message: The user's message.
        thread_id: Conversation UUID.
        checkpointer: LangGraph checkpointer (Postgres in the app).
        user_context: Facts for the system prompt; defaults to `UserContext()`.

    Yields:
        Pieces of the assistant's reply, in order.
    """
    agent = _build_agent(checkpointer, user_context)
    with propagate_attributes(
            user_id=str(thread_id),
            tags=["dev"]):
        async for chunk, metadata in agent.astream(
                {"messages": [{"role": "user", "content": message}]},
                config=thread_config(thread_id),
                stream_mode="messages",
        ):
            if (
                    isinstance(chunk, AIMessageChunk)
                    and isinstance(metadata, dict)
                    and metadata.get("langgraph_node") == "model"
                    and chunk.text
            ):
                yield chunk.text


async def chat_history(
        thread_id: UUID, checkpointer: BaseCheckpointSaver[Any]
) -> list[HistoryMessage]:
    """Returns a conversation's visible turns, oldest first.

    Read through the agent graph: its `messages` channel is stored as deltas, so
    the raw checkpoint alone doesn't hold the full list.
    """
    agent = _build_agent(checkpointer)
    state = await agent.aget_state(thread_config(thread_id))
    return visible_turns(state.values.get("messages", []), thread_id)
