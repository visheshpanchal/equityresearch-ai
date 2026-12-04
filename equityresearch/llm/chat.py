"""Chat model factory. Provider and model are switched via `.env`."""

from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langfuse.langchain import CallbackHandler

from equityresearch.config import get_settings


def get_chat_model(**overrides: Any) -> BaseChatModel:
    """Builds the configured chat model.

    Args:
        **overrides: Extra kwargs forwarded to `init_chat_model`
            (e.g. `temperature`, `max_tokens`).

    Returns:
        A LangChain chat model.
    """
    s = get_settings()
    callback = CallbackHandler()
    kwargs: dict[str, Any] = {"temperature": s.llm_temperature}
    if s.llm_api_key:
        kwargs["api_key"] = s.llm_api_key.get_secret_value()
    kwargs.update(overrides)
    model: BaseChatModel = init_chat_model(
        s.llm_model, model_provider=s.llm_provider,
        callbacks=[callback],
        **kwargs
    )
    return model
