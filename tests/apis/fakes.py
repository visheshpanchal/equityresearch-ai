"""In-memory stand-ins for the repositories (same methods), for API tests."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from equityresearch.db.models import Chat, Project


class Clock:
    """Ticks one second per call, so timestamps are distinct and ordered."""

    def __init__(self) -> None:
        self._now = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        self._now += timedelta(seconds=1)
        return self._now


class FakeChatRepository:
    """In-memory ChatRepository."""

    def __init__(self, clock: Clock) -> None:
        self.rows: dict[UUID, Chat] = {}
        self._now = clock

    async def list_all(self) -> Sequence[Chat]:
        return sorted(self.rows.values(), key=lambda c: c.updated_at, reverse=True)

    async def list_for_project(self, project_id: UUID) -> Sequence[Chat]:
        return [c for c in await self.list_all() if c.project_id == project_id]

    async def get(self, chat_id: UUID) -> Chat | None:
        return self.rows.get(chat_id)

    async def get_by_thread(self, thread_id: UUID) -> Chat | None:
        return next((c for c in self.rows.values() if c.thread_id == thread_id), None)

    async def create(
        self, chat_id: UUID, project_id: UUID, thread_id: UUID, title: str
    ) -> Chat:
        now = self._now()
        chat = Chat(
            id=chat_id,
            project_id=project_id,
            thread_id=thread_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        self.rows[chat.id] = chat
        return chat

    async def rename(self, chat: Chat, title: str) -> Chat:
        chat.title = title
        chat.updated_at = self._now()
        return chat

    async def touch(self, chat: Chat) -> Chat:
        chat.updated_at = self._now()
        return chat

    async def delete(self, chat: Chat) -> None:
        del self.rows[chat.id]


class FakeProjectRepository:
    """In-memory ProjectRepository; deleting a project cascades to its chats."""

    def __init__(self, clock: Clock, chats: FakeChatRepository) -> None:
        self.rows: dict[UUID, Project] = {}
        self._now = clock
        self._chats = chats

    async def list_all(self) -> Sequence[Project]:
        return sorted(self.rows.values(), key=lambda p: p.created_at)

    async def get(self, project_id: UUID) -> Project | None:
        return self.rows.get(project_id)

    async def create(self, name: str, project_id: UUID | None = None) -> Project:
        now = self._now()
        project = Project(
            id=project_id or uuid4(), name=name, created_at=now, updated_at=now
        )
        self.rows[project.id] = project
        return project

    async def rename(self, project: Project, name: str) -> Project:
        project.name = name
        project.updated_at = self._now()
        return project

    async def delete(self, project: Project) -> None:
        del self.rows[project.id]
        for chat in list(self._chats.rows.values()):
            if chat.project_id == project.id:
                del self._chats.rows[chat.id]
