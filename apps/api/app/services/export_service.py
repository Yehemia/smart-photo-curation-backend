from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from apps.api.app.integrations import celery_client, r2
from apps.api.app.models.export_job import ExportJob
from apps.api.app.repositories import export_repository, photo_repository
from apps.api.app.schemas.export import ExportDownloadResponse, ExportJobResponse
from apps.api.app.services import project_service

_DOWNLOAD_EXPIRES_IN = 900


def _to_response(
    job: ExportJob,
    *,
    project_name: str | None = None,
    photo_count: int | None = None,
) -> ExportJobResponse:
    return ExportJobResponse(
        id=job.id,
        project_id=job.project_id,
        project_name=project_name if project_name is not None else job.project.name,
        status=job.status,
        photo_count=photo_count,
        object_key=job.object_key,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


def _get_owned_export(db: Session, export_id: str, user_id: str) -> ExportJob:
    job = export_repository.get_export_job_with_project(db, export_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export job not found")
    if job.project.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this export job",
        )
    return job


def list_exports(
    db: Session,
    *,
    user_id: str,
    project_id: str | None = None,
) -> list[ExportJobResponse]:
    if project_id is not None:
        project_service.get_owned_project(db, project_id, user_id)

    jobs = export_repository.list_export_jobs(db, user_id=user_id, project_id=project_id)
    keep_counts = export_repository.count_keep_photos_by_project_ids(
        db,
        list({job.project_id for job in jobs}),
    )
    return [_to_response(job, photo_count=keep_counts.get(job.project_id, 0)) for job in jobs]


def create_export(db: Session, project_id: str, user_id: str) -> ExportJobResponse:
    project = project_service.get_owned_project(db, project_id, user_id)
    keep_count = photo_repository.count_keep_photos_in_project(db, project.id)
    if keep_count == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No photos marked as Keep in this project",
        )

    job = export_repository.create_export_job(db, project.id)
    celery_client.enqueue_export_zip(export_job_id=job.id)
    db.commit()
    db.refresh(job)
    return _to_response(job, project_name=project.name, photo_count=keep_count)


def get_export(db: Session, export_id: str, user_id: str) -> ExportJobResponse:
    job = _get_owned_export(db, export_id, user_id)
    keep_count = photo_repository.count_keep_photos_in_project(db, job.project_id)
    return _to_response(job, photo_count=keep_count)


def get_export_download(db: Session, export_id: str, user_id: str) -> ExportDownloadResponse:
    job = _get_owned_export(db, export_id, user_id)
    if job.status != "completed" or not job.object_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Export job is not ready for download (status: {job.status})",
        )

    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", job.project.name).strip("-") or "project"
    url = r2.create_presigned_get_url(
        key=job.object_key,
        expires_in=_DOWNLOAD_EXPIRES_IN,
        download_filename=f"{safe_name}-keep.zip",
    )
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=_DOWNLOAD_EXPIRES_IN)
    return ExportDownloadResponse(
        export_id=job.id,
        download_url=url,
        expires_in=_DOWNLOAD_EXPIRES_IN,
        expires_at=expires_at,
    )
