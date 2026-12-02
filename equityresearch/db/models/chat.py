import uuid

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from equityresearch.db.base import Base, TimestampMixin

CHAT_TITLE_MAX = 200


class Chat(TimestampMixin, Base):
    """Chat table schema: one conversation inside a project.

    The messages themselves live in the LangGraph checkpointer under `thread_id`.
    """

    __tablename__ = "chats"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    thread_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    title: Mapped[str] = mapped_column(String(CHAT_TITLE_MAX))

    def __repr__(self) -> str:
        return f"Chat(id={self.id!s}, title={self.title!r})"
