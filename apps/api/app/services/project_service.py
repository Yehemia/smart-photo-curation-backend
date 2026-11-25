from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from apps.api.app.integrations import r2
from apps.api.app.models.project import Project
from apps.api.app.repositories import project_repository
from apps.api.app.schemas.project import (
    ProjectCreateRequest,
    ProjectDetailResponse,
    ProjectResponse,
    ProjectStats,
    ProjectUpdateRequest,
)


def get_owned_project(db: Session, project_id: str, user_id: str) -> Project:
    project = project_repository.get_project_by_id(db, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    if project.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project",
        )
    return project


def list_projects(db: Session, user_id: str) -> list[ProjectResponse]:
    projects = project_repository.list_projects_by_user(db, user_id)
    stats_map = project_repository.get_stats_for_projects(db, [p.id for p in projects])
    return [
        ProjectResponse(
            id=p.id,
            user_id=p.user_id,
            name=p.name,
            description=p.description,
            created_at=p.created_at,
            stats=stats_map.get(p.id, ProjectStats()),
        )
        for p in projects
    ]


def create_project(db: Session, user_id: str, payload: ProjectCreateRequest) -> ProjectResponse:
    if not payload.name.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Project name cannot be blank",
        )
    project = project_repository.create_project(db, user_id, payload.name, payload.description)
    return ProjectResponse(
        id=project.id,
        user_id=project.user_id,
        name=project.name,
        description=project.description,
        created_at=project.created_at,
        stats=ProjectStats(),
    )


def get_project_detail(db: Session, project_id: str, user_id: str) -> ProjectDetailResponse:
    project = get_owned_project(db, project_id, user_id)
    stats = project_repository.get_stats_for_projects(db, [project.id]).get(project.id, ProjectStats())
    expressions = project_repository.get_expression_counts(db, project.id)
    return ProjectDetailResponse(
        id=project.id,
        user_id=project.user_id,
        name=project.name,
        description=project.description,
        created_at=project.created_at,
        stats=stats,
        expression_counts=expressions,
    )


def update_project(
    db: Session,
    project_id: str,
    user_id: str,
    payload: ProjectUpdateRequest,
) -> ProjectResponse:
    project = get_owned_project(db, project_id, user_id)
    if payload.name is not None and not payload.name.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Project name cannot be blank",
        )
    update_description = "description" in payload.model_fields_set
    updated = project_repository.update_project(
        db,
        project,
        name=payload.name,
        description=payload.description,
        update_description=update_description,
    )
    stats = project_repository.get_stats_for_projects(db, [updated.id]).get(updated.id, ProjectStats())
    return ProjectResponse(
        id=updated.id,
        user_id=updated.user_id,
        name=updated.name,
        description=updated.description,
        created_at=updated.created_at,
        stats=stats,
    )


def delete_project(db: Session, project_id: str, user_id: str) -> None:
    project = get_owned_project(db, project_id, user_id)
    object_keys = project_repository.get_project_object_keys(db, project.id)
    project_repository.delete_project(db, project)
    r2.delete_objects(object_keys)
