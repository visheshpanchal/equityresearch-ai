from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import Field, StringConstraints

from equityresearch.api.deps import ChatRepoDep, CheckpointerDep, ProjectRepoDep
from equityresearch.api.schemas import CamelModel
from equityresearch.db.models import Project
from equityresearch.db.models.project import PROJECT_NAME_MAX

router = APIRouter(prefix="/projects", tags=["projects"])

ProjectName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=PROJECT_NAME_MAX),
]


class ProjectCreate(CamelModel):
    """Body for creating a project."""

    id: UUID | None = Field(
        default=None, description="UUID chosen by the client; generated if omitted."
    )
    name: ProjectName


class ProjectUpdate(CamelModel):
    """Body for renaming a project."""

    name: ProjectName


class ProjectOut(CamelModel):
    """A project as the frontend sees it."""

    id: UUID
    name: str
    created_at: datetime = Field(description="Serialised as `createdAt`.")
    updated_at: datetime = Field(description="Serialised as `updatedAt`.")


async def _get_or_404(repo: ProjectRepoDep, project_id: UUID) -> Project:
    project = await repo.get(project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project


@router.get("")
async def list_projects(repo: ProjectRepoDep) -> list[ProjectOut]:
    """Lists all projects, oldest first."""
    return [ProjectOut.model_validate(p) for p in await repo.list_all()]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(body: ProjectCreate, repo: ProjectRepoDep) -> ProjectOut:
    """Creates a project."""
    if body.id is not None and await repo.get(body.id) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A project with this id already exists"
        )
    return ProjectOut.model_validate(await repo.create(body.name, body.id))


@router.get("/{project_id}")
async def get_project(project_id: UUID, repo: ProjectRepoDep) -> ProjectOut:
    """Returns one project."""
    return ProjectOut.model_validate(await _get_or_404(repo, project_id))


@router.patch("/{project_id}")
async def rename_project(
    project_id: UUID, body: ProjectUpdate, repo: ProjectRepoDep
) -> ProjectOut:
    """Renames a project."""
    project = await _get_or_404(repo, project_id)
    return ProjectOut.model_validate(await repo.rename(project, body.name))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID,
    repo: ProjectRepoDep,
    chats: ChatRepoDep,
    checkpointer: CheckpointerDep,
) -> Response:
    """Deletes a project, its chats (database cascade) and their conversation memory."""
    project = await _get_or_404(repo, project_id)
    thread_ids = [c.thread_id for c in await chats.list_for_project(project_id)]
    await repo.delete(project)
    for thread_id in thread_ids:
        await checkpointer.adelete_thread(str(thread_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
