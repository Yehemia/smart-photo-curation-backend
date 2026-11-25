from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from apps.api.app.models.face import Face
from apps.api.app.models.photo import Photo
from apps.api.app.models.prediction import Prediction
from apps.api.app.models.processing_job import ProcessingJob
from apps.api.app.models.project import Project


def create_uploading_photos(db: Session, photos: list[Photo]) -> list[Photo]:
    db.add_all(photos)
    db.commit()
    for photo in photos:
        db.refresh(photo)
    return photos


def get_project_photos_by_ids(
    db: Session,
    project_id: str,
    photo_ids: list[str],
) -> list[Photo]:
    if not photo_ids:
        return []
    stmt = select(Photo).where(
        Photo.project_id == project_id,
        Photo.id.in_(photo_ids),
    )
    return list(db.scalars(stmt).all())


def create_processing_job(db: Session, photo: Photo) -> ProcessingJob:
    job = ProcessingJob(photo_id=photo.id, status="queued", attempts=0)
    db.add(job)
    db.flush()
    return job


def get_photo_with_project(db: Session, photo_id: str) -> Photo | None:
    stmt = (
        select(Photo)
        .options(
            selectinload(Photo.project),
            selectinload(Photo.faces).selectinload(Face.predictions),
            selectinload(Photo.processing_jobs),
        )
        .where(Photo.id == photo_id)
    )
    return db.scalar(stmt)


def list_photos(
    db: Session,
    *,
    user_id: str,
    project_id: str | None = None,
    expression: str | None = None,
    curation_status: str | None = None,
    processing_status: str | None = None,
    has_faces: bool | None = None,
    page: int = 1,
    page_size: int = 24,
) -> tuple[list[Photo], int]:
    filters = [Project.user_id == user_id]
    if project_id is not None:
        filters.append(Photo.project_id == project_id)
    if curation_status is not None:
        filters.append(Photo.curation_status == curation_status)
    if processing_status is not None:
        filters.append(Photo.processing_status == processing_status)
    if has_faces is True:
        filters.append(Photo.faces.any())
    elif has_faces is False:
        filters.append(~Photo.faces.any())
    if expression is not None:
        filters.append(Photo.faces.any(Face.predictions.any(Prediction.predicted_label == expression)))

    total_stmt = (
        select(func.count(Photo.id))
        .join(Project, Photo.project_id == Project.id)
        .where(*filters)
    )
    total = int(db.scalar(total_stmt) or 0)

    if total == 0:
        return [], 0

    stmt = (
        select(Photo)
        .join(Project, Photo.project_id == Project.id)
        .options(selectinload(Photo.faces).selectinload(Face.predictions))
        .where(*filters)
        .order_by(Photo.created_at.desc(), Photo.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = list(db.scalars(stmt).all())
    return items, total


def count_keep_photos_in_project(db: Session, project_id: str) -> int:
    stmt = select(func.count(Photo.id)).where(
        Photo.project_id == project_id,
        Photo.curation_status == "keep",
    )
    return int(db.scalar(stmt) or 0)
