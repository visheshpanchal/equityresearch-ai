from typing import Any

from langchain.embeddings import init_embeddings
from langchain_core.embeddings import Embeddings
from langfuse.langchain import CallbackHandler

from equityresearch.config import get_settings


def get_embedder() -> Embeddings:
    """Returns the configured embedder.
    """
    s = get_settings()
    callback = CallbackHandler()
    kwargs: dict[str, Any] = {}
    if s.llm_api_key:
        kwargs["api_key"] = s.llm_api_key.get_secret_value()
    embed: Embeddings = init_embeddings(
        s.llm_model, model_provider=s.llm_provider,
        callable=[callback],
        **kwargs
    )
    return embed
