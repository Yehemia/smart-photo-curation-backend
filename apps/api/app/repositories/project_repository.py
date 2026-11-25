from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.app.models.export_job import ExportJob
from apps.api.app.models.face import Face
from apps.api.app.models.photo import Photo
from apps.api.app.models.prediction import Prediction
from apps.api.app.models.project import Project
from apps.api.app.schemas.project import ProjectStats

_PROCESSING_FIELDS = {"uploading", "queued", "processing", "completed", "failed"}
_CURATION_FIELDS = {"pending", "keep", "reject"}


def list_projects_by_user(db: Session, user_id: str) -> list[Project]:
    stmt = (
        select(Project)
        .where(Project.user_id == user_id)
        .order_by(Project.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_project_by_id(db: Session, project_id: str) -> Project | None:
    return db.get(Project, project_id)


def get_stats_for_projects(db: Session, project_ids: list[str]) -> dict[str, ProjectStats]:
    stats_map = {pid: ProjectStats() for pid in project_ids}
    if not project_ids:
        return stats_map

    rows = db.execute(
        select(
            Photo.project_id,
            Photo.processing_status,
            Photo.curation_status,
            func.count(Photo.id),
        )
        .where(Photo.project_id.in_(project_ids))
        .group_by(Photo.project_id, Photo.processing_status, Photo.curation_status)
    ).all()

    for pid, proc_status, cur_status, count in rows:
        stat = stats_map[pid]
        stat.total_photos += count
        if proc_status in _PROCESSING_FIELDS:
            setattr(stat, proc_status, getattr(stat, proc_status) + count)
        if cur_status in _CURATION_FIELDS:
            setattr(stat, cur_status, getattr(stat, cur_status) + count)

    return stats_map


def get_expression_counts(db: Session, project_id: str) -> dict[str, int]:
    rows = db.execute(
        select(Prediction.predicted_label, func.count(Prediction.id))
        .join(Face, Prediction.face_id == Face.id)
        .join(Photo, Face.photo_id == Photo.id)
        .where(Photo.project_id == project_id)
        .group_by(Prediction.predicted_label)
    ).all()
    return {label: int(count) for label, count in rows}


def get_project_object_keys(db: Session, project_id: str) -> list[str]:
    photo_rows = db.execute(
        select(Photo.object_key, Photo.thumbnail_key).where(Photo.project_id == project_id)
    ).all()
    export_keys = db.scalars(
        select(ExportJob.object_key).where(
            ExportJob.project_id == project_id,
            ExportJob.object_key.is_not(None),
        )
    ).all()

    keys: list[str] = []
    for object_key, thumbnail_key in photo_rows:
        if object_key:
            keys.append(object_key)
        if thumbnail_key:
            keys.append(thumbnail_key)
    for key in export_keys:
        if key:
            keys.append(key)
    return keys


def create_project(db: Session, user_id: str, name: str, description: str | None) -> Project:
    project = Project(
        user_id=user_id,
        name=name.strip(),
        description=description.strip() if description is not None else None,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def update_project(
    db: Session,
    project: Project,
    name: str | None,
    description: str | None,
    update_description: bool,
) -> Project:
    if name is not None:
        project.name = name.strip()
    if update_description:
        project.description = description.strip() if description is not None else None
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, project: Project) -> None:
    db.delete(project)
    db.commit()
