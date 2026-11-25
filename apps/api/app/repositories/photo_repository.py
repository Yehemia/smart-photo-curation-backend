from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.app.models.photo import Photo
from apps.api.app.models.processing_job import ProcessingJob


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
