"""Which stored messages the chat UI shows."""

from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from equityresearch.memory import visible_turns


def test_empty() -> None:
    assert visible_turns([], uuid4()) == []


def test_keeps_only_visible_turns() -> None:
    thread_id = uuid4()
    messages = [
        SystemMessage("system", id="s"),
        HumanMessage("Price of AAPL?", id="u1"),
        AIMessage("", id="a1", tool_calls=[{"name": "quote", "args": {}, "id": "c1"}]),
        ToolMessage("189.2", tool_call_id="c1", id="t1"),
        AIMessage([{"type": "text", "text": "It is $189.20."}], id="a2"),
        AIMessage("   ", id="a3"),
        HumanMessage("Thanks"),
    ]
    assert [(m.id, m.role, m.content) for m in visible_turns(messages, thread_id)] == [
        ("u1", "user", "Price of AAPL?"),
        ("a2", "assistant", "It is $189.20."),
        (f"{thread_id}:6", "user", "Thanks"),
    ]
