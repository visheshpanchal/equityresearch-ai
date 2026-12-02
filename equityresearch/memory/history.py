from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage


@dataclass(frozen=True)
class HistoryMessage:
    """One visible turn: what the user typed or what the assistant answered."""

    id: str
    role: Literal["user", "assistant"]
    content: str


def visible_turns(
    messages: Sequence[BaseMessage], thread_id: UUID
) -> list[HistoryMessage]:
    """Keeps the user/assistant messages that have text, oldest first.

    Tool calls, tool results, system messages and assistant steps without text are
    left out: they are the agent's working, not the conversation.
    """
    turns = []
    for i, message in enumerate(messages):
        if isinstance(message, HumanMessage):
            role: Literal["user", "assistant"] = "user"
        elif isinstance(message, AIMessage):
            role = "assistant"
        else:
            continue
        text = message.text
        if text.strip():
            turns.append(
                HistoryMessage(
                    id=message.id or f"{thread_id}:{i}", role=role, content=text
                )
            )
    return turns
