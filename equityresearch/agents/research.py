"""Equity research deep agent (skeleton)."""

from datetime import date
from typing import Any

from deepagents import create_deep_agent

from equityresearch.llm import get_chat_model
from equityresearch.prompts import prompt_library


def build_research_agent(tools: list[Any] | None = None) -> Any:
    """Builds the research agent graph.

    Args:
        tools: LangChain tools to expose to the agent.

    Returns:
        A compiled LangGraph graph.
    """
    system_prompt = prompt_library().render(
        "equity_analyst", variables={"today": date.today().isoformat()}
    )
    return create_deep_agent(
        model=get_chat_model(), tools=tools or [], system_prompt=system_prompt
    )
