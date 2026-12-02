from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from equityresearch.db.models import Chat


class ChatRepository:
    """CRUD Operation"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_all(self) -> Sequence[Chat]:
        """Returns every chat, most recently used first."""
        result = await self.session.scalars(
            select(Chat).order_by(Chat.updated_at.desc(), Chat.id)
        )
        return result.all()

    async def list_for_project(self, project_id: UUID) -> Sequence[Chat]:
        """Returns one project's chats, most recently used first."""
        result = await self.session.scalars(
            select(Chat)
            .where(Chat.project_id == project_id)
            .order_by(Chat.updated_at.desc(), Chat.id)
        )
        return result.all()

    async def get(self, chat_id: UUID) -> Chat | None:
        """Returns one chat, or None if it doesn't exist."""
        return await self.session.get(Chat, chat_id)

    async def get_by_thread(self, thread_id: UUID) -> Chat | None:
        """Returns the chat that owns a conversation thread, if any."""
        result = await self.session.scalars(
            select(Chat).where(Chat.thread_id == thread_id)
        )
        return result.first()

    async def create(
        self, chat_id: UUID, project_id: UUID, thread_id: UUID, title: str
    ) -> Chat:
        """Creates a chat with ids chosen by the client."""
        chat = Chat(id=chat_id, project_id=project_id, thread_id=thread_id, title=title)
        self.session.add(chat)
        await self.session.commit()
        return chat

    async def rename(self, chat: Chat, title: str) -> Chat:
        """Renames a chat."""
        chat.title = title
        await self.session.commit()
        return chat

    async def touch(self, chat: Chat) -> Chat:
        """Marks a chat as just used (bumps `updated_at`)."""
        chat.updated_at = datetime.now(UTC)
        await self.session.commit()
        return chat

    async def delete(self, chat: Chat) -> None:
        """Deletes a chat."""
        await self.session.delete(chat)
        await self.session.commit()
