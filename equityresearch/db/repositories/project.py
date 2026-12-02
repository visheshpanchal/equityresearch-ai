from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from equityresearch.db.models import Project


class ProjectRepository:
    """CRUD for `Project` rows."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_all(self) -> Sequence[Project]:
        """Returns every project, oldest first."""
        result = await self.session.scalars(
            select(Project).order_by(Project.created_at, Project.id)
        )
        return result.all()

    async def get(self, project_id: UUID) -> Project | None:
        """Returns one project, or None if it doesn't exist."""
        return await self.session.get(Project, project_id)

    async def create(self, name: str, project_id: UUID | None = None) -> Project:
        """Creates a project; `project_id` is the client's UUID, else generated."""
        project = (
            Project(name=name)
            if project_id is None
            else Project(id=project_id, name=name)
        )
        self.session.add(project)
        await self.session.commit()
        return project

    async def rename(self, project: Project, name: str) -> Project:
        """Renames a project."""
        project.name = name
        await self.session.commit()
        return project

    async def delete(self, project: Project) -> None:
        """Deletes a project."""
        await self.session.delete(project)
        await self.session.commit()
