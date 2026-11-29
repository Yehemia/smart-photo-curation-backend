from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from apps.api.app.core.config import settings
from apps.api.app.integrations import celery_client, r2
from apps.api.app.models.export_job import ExportJob
from apps.api.app.repositories import export_repository, photo_repository
from apps.api.app.schemas.export import ExportDownloadResponse, ExportJobResponse
from apps.api.app.services import project_service

logger = logging.getLogger(__name__)

_DOWNLOAD_EXPIRES_IN = 900
_ACTIVE_EXPORT_STATUSES = {"queued", "processing"}


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _fail_stale_jobs(db: Session, jobs: list[ExportJob]) -> bool:
    timeout = timedelta(seconds=settings.export_job_timeout_seconds)
    now = datetime.now(timezone.utc)
    changed = False
    for job in jobs:
        if job.status not in _ACTIVE_EXPORT_STATUSES:
            continue
        if now - _as_utc(job.created_at) <= timeout:
            continue
        if job.status == "queued":
            job.error_message = (
                "Export timed out in queue because the background worker did not respond. "
                "Please try again."
            )
        else:
            job.error_message = "Export timed out while generating the ZIP archive. Please try again."
        job.status = "failed"
        job.completed_at = now
        changed = True
    if changed:
        db.commit()
    return changed


def _to_response(job: ExportJob, *, project_name: str | None = None) -> ExportJobResponse:
    return ExportJobResponse(
        id=job.id,
        project_id=job.project_id,
        project_name=project_name if project_name is not None else job.project.name,
        status=job.status,
        photo_count=job.photo_count,
        object_key=job.object_key,
        error_message=job.error_message,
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
    _fail_stale_jobs(db, jobs)
    return [_to_response(job) for job in jobs]


def create_export(db: Session, project_id: str, user_id: str) -> ExportJobResponse:
    project = project_service.get_owned_project(db, project_id, user_id)
    keep_count = photo_repository.count_keep_photos_in_project(db, project.id)
    if keep_count == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No photos marked as Keep in this project",
        )

    active_jobs = export_repository.list_active_export_jobs_for_project(db, project.id)
    _fail_stale_jobs(db, active_jobs)
    if any(active.status in _ACTIVE_EXPORT_STATUSES for active in active_jobs):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An export is already in progress for this project. Please wait for it to finish.",
        )

    job = export_repository.create_export_job(db, project.id, photo_count=keep_count)
    db.commit()
    db.refresh(job)
    try:
        celery_client.enqueue_export_zip(export_job_id=job.id)
    except Exception as exc:
        logger.exception("Failed to enqueue export job %s", job.id)
        job.status = "failed"
        job.error_message = "Failed to start ZIP export: background queue is unavailable. Please try again later."
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=job.error_message,
        ) from exc

    return _to_response(job, project_name=project.name)


def get_export(db: Session, export_id: str, user_id: str) -> ExportJobResponse:
    job = _get_owned_export(db, export_id, user_id)
    _fail_stale_jobs(db, [job])
    return _to_response(job)


def get_export_download(db: Session, export_id: str, user_id: str) -> ExportDownloadResponse:
    job = _get_owned_export(db, export_id, user_id)
    _fail_stale_jobs(db, [job])
    if job.status == "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=job.error_message or "Export job failed",
        )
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
