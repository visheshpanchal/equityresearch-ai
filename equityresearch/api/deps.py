"""Shared FastAPI dependencies. Depends are used api functions."""

from typing import Annotated, Any

from fastapi import Depends, Request
from langgraph.checkpoint.base import BaseCheckpointSaver
from qdrant_client import AsyncQdrantClient
from sqlalchemy.ext.asyncio import AsyncSession

from equityresearch.db.repositories import ChatRepository, ProjectRepository
from equityresearch.db.session import get_session
from equityresearch.vectorstore import get_qdrant_client


def get_checkpointer(request: Request) -> BaseCheckpointSaver[Any]:
    """Returns the conversation-memory checkpointer opened at startup."""
    checkpointer: BaseCheckpointSaver[Any] = request.app.state.checkpointer
    return checkpointer


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_project_repository(session: SessionDep) -> ProjectRepository:
    """Returns the project repository bound to this request's session."""
    return ProjectRepository(session)


def get_chat_repository(session: SessionDep) -> ChatRepository:
    """Returns the chat repository bound to this request's session."""
    return ChatRepository(session)


QdrantDep = Annotated[AsyncQdrantClient, Depends(get_qdrant_client)]
CheckpointerDep = Annotated[BaseCheckpointSaver[Any], Depends(get_checkpointer)]
ProjectRepoDep = Annotated[ProjectRepository, Depends(get_project_repository)]
ChatRepoDep = Annotated[ChatRepository, Depends(get_chat_repository)]
