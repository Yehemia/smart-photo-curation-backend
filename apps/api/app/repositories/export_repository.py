from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from apps.api.app.models.export_job import ExportJob
from apps.api.app.models.photo import Photo
from apps.api.app.models.project import Project


def list_export_jobs(
    db: Session,
    *,
    user_id: str,
    project_id: str | None = None,
) -> list[ExportJob]:
    stmt = (
        select(ExportJob)
        .join(Project, ExportJob.project_id == Project.id)
        .options(selectinload(ExportJob.project))
        .where(Project.user_id == user_id)
    )
    if project_id is not None:
        stmt = stmt.where(ExportJob.project_id == project_id)
    stmt = stmt.order_by(ExportJob.created_at.desc(), ExportJob.id.desc())
    return list(db.scalars(stmt).all())


def get_export_job_with_project(db: Session, export_id: str) -> ExportJob | None:
    stmt = (
        select(ExportJob)
        .options(selectinload(ExportJob.project))
        .where(ExportJob.id == export_id)
    )
    return db.scalar(stmt)


def create_export_job(db: Session, project_id: str) -> ExportJob:
    job = ExportJob(project_id=project_id, status="queued")
    db.add(job)
    db.flush()
    return job


def count_keep_photos_by_project_ids(db: Session, project_ids: list[str]) -> dict[str, int]:
    if not project_ids:
        return {}
    rows = db.execute(
        select(Photo.project_id, func.count(Photo.id))
        .where(Photo.project_id.in_(project_ids), Photo.curation_status == "keep")
        .group_by(Photo.project_id)
    ).all()
    return {pid: int(count) for pid, count in rows}
