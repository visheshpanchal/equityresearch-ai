import uuid

from sqlalchemy import String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from equityresearch.db.base import Base, TimestampMixin

PROJECT_NAME_MAX = 120


class Project(TimestampMixin, Base):
    """Project table schema."""

    __tablename__ = "projects"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(PROJECT_NAME_MAX))

    def __repr__(self) -> str:
        return f"Project(id={self.id!s}, name={self.name!r})"
