"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends
from qdrant_client import AsyncQdrantClient
from sqlalchemy.ext.asyncio import AsyncSession

from equityresearch.db.session import get_session
from equityresearch.vectorstore import get_qdrant_client

SessionDep = Annotated[AsyncSession, Depends(get_session)]
QdrantDep = Annotated[AsyncQdrantClient, Depends(get_qdrant_client)]
