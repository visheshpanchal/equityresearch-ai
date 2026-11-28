"""Embedding backends behind a common interface."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from equityresearch.config import get_settings


class Embedder(ABC):
    """Turns text into dense vectors."""

    dim: int

    @abstractmethod
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embeds a batch of documents."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Embeds a single search query."""


class FastEmbedEmbedder(Embedder):
    """Local ONNX embeddings via fastembed."""

    def __init__(self, model_name: str, dim: int) -> None:
        from fastembed import TextEmbedding

        self.dim = dim
        self._model = TextEmbedding(model_name=model_name)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embeds a batch of documents."""
        return [v.tolist() for v in self._model.embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        """Embeds a single search query."""
        vector: list[float] = next(iter(self._model.query_embed(text))).tolist()
        return vector


def get_embedder() -> Embedder:
    """Returns the configured embedder."""
    s = get_settings()
    return FastEmbedEmbedder(s.embedding_model, s.embedding_dim)
