"""Qdrant client and collection bootstrap."""

from functools import cache

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams

from equityresearch.config import get_settings


@cache
def get_qdrant_client() -> AsyncQdrantClient:
    """Returns the shared async Qdrant client."""
    s = get_settings()
    api_key = s.qdrant_api_key.get_secret_value() if s.qdrant_api_key else None
    return AsyncQdrantClient(url=s.qdrant_url, api_key=api_key)


async def ensure_collection(name: str | None = None, dim: int | None = None) -> bool:
    """Creates the collection if missing.

    Returns:
        True if it was created, False if it already existed.
    """
    s = get_settings()
    name = name or s.qdrant_collection
    client = get_qdrant_client()
    if await client.collection_exists(name):
        return False
    await client.create_collection(
        name,
        vectors_config=VectorParams(
            size=dim or s.embedding_dim, distance=Distance.COSINE
        ),
    )
    return True
