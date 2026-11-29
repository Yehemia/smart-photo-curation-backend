from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from apps.api.app.models.export_job import ExportJob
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


def create_export_job(db: Session, project_id: str, photo_count: int | None = None) -> ExportJob:
    job = ExportJob(project_id=project_id, status="queued", photo_count=photo_count)
    db.add(job)
    db.flush()
    return job


def list_active_export_jobs_for_project(db: Session, project_id: str) -> list[ExportJob]:
    stmt = (
        select(ExportJob)
        .where(
            ExportJob.project_id == project_id,
            ExportJob.status.in_(("queued", "processing")),
        )
        .order_by(ExportJob.created_at.desc())
    )
    return list(db.scalars(stmt).all())
