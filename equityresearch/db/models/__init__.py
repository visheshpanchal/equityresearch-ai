"""Import every model here so Alembic autogenerate can see it."""

from equityresearch.db.base import Base
from equityresearch.db.models.chat import Chat
from equityresearch.db.models.project import Project

__all__ = ["Base", "Chat", "Project"]
