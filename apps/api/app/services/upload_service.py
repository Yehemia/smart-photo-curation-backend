from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from apps.api.app.core.config import settings
from apps.api.app.integrations import celery_client, r2
from apps.api.app.models.photo import Photo
from apps.api.app.models.processing_job import ProcessingJob
from apps.api.app.repositories import photo_repository
from apps.api.app.schemas.upload import (
    ALLOWED_MIME_EXTENSIONS,
    BatchUploadUrlsRequest,
    BatchUploadUrlsResponse,
    ConfirmedPhotoItem,
    ConfirmUploadsRequest,
    ConfirmUploadsResponse,
    PresignedUploadItem,
)
from apps.api.app.services import project_service

logger = logging.getLogger(__name__)

_PRESIGN_EXPIRES_IN = 900


def create_batch_upload_urls(
    db: Session,
    project_id: str,
    user_id: str,
    payload: BatchUploadUrlsRequest,
) -> BatchUploadUrlsResponse:
    project = project_service.get_owned_project(db, project_id, user_id)
    max_bytes = settings.max_upload_file_size_mb * 1024 * 1024

    for item in payload.files:
        if item.file_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"File '{item.filename}' exceeds maximum allowed size of "
                    f"{settings.max_upload_file_size_mb} MB"
                ),
            )

    photos: list[Photo] = []
    presigned_items: list[PresignedUploadItem] = []

    for item in payload.files:
        photo_id = str(uuid.uuid4())
        ext = ALLOWED_MIME_EXTENSIONS[item.mime_type]
        object_key = f"originals/{project.id}/{photo_id}.{ext}"

        photo = Photo(
            id=photo_id,
            project_id=project.id,
            object_key=object_key,
            filename=item.filename,
            mime_type=item.mime_type,
            file_size=item.file_size,
            processing_status="uploading",
            curation_status="pending",
        )
        photos.append(photo)

        upload_url = r2.create_presigned_put_url(
            key=object_key,
            content_type=item.mime_type,
            expires_in=_PRESIGN_EXPIRES_IN,
        )
        presigned_items.append(
            PresignedUploadItem(
                photo_id=photo_id,
                filename=item.filename,
                object_key=object_key,
                mime_type=item.mime_type,
                upload_url=upload_url,
                expires_in=_PRESIGN_EXPIRES_IN,
            )
        )

    photo_repository.create_uploading_photos(db, photos)
    return BatchUploadUrlsResponse(items=presigned_items)


def confirm_batch_uploads(
    db: Session,
    project_id: str,
    user_id: str,
    payload: ConfirmUploadsRequest,
) -> ConfirmUploadsResponse:
    project = project_service.get_owned_project(db, project_id, user_id)
    unique_ids = list(dict.fromkeys(payload.photo_ids))

    photos = photo_repository.get_project_photos_by_ids(db, project.id, unique_ids)
    photos_by_id = {p.id: p for p in photos}

    not_found = [pid for pid in unique_ids if pid not in photos_by_id]
    if not_found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Photos not found in project: {', '.join(not_found)}",
        )

    missing_in_storage: list[str] = []
    confirmed_items: list[ConfirmedPhotoItem] = []
    pending_enqueues: list[tuple[Photo, ProcessingJob, str]] = []

    for pid in unique_ids:
        photo = photos_by_id[pid]
        if photo.processing_status in {"queued", "processing", "completed"}:
            confirmed_items.append(
                ConfirmedPhotoItem(
                    photo_id=photo.id,
                    job_id=None,
                    task_id=None,
                    processing_status=photo.processing_status,
                )
            )
            continue

        head = r2.head_object(photo.object_key)
        if head is None or int(head.get("ContentLength", 0)) <= 0:
            missing_in_storage.append(photo.id)
            continue

        job = photo_repository.create_processing_job(db, photo)
        task_id = str(uuid.uuid4())
        job.task_id = task_id
        photo.processing_status = "queued"
        photo.file_size = int(head.get("ContentLength", photo.file_size))
        pending_enqueues.append((photo, job, task_id))

        confirmed_items.append(
            ConfirmedPhotoItem(
                photo_id=photo.id,
                job_id=job.id,
                task_id=task_id,
                processing_status=photo.processing_status,
            )
        )

    if missing_in_storage:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded object not found in storage for photo_ids: {', '.join(missing_in_storage)}",
        )

    db.commit()
    for idx, (photo, job, task_id) in enumerate(pending_enqueues):
        try:
            celery_client.enqueue_process_photo(photo_id=photo.id, job_id=job.id, task_id=task_id)
        except Exception as exc:
            logger.exception("Failed to enqueue processing job %s for photo %s", job.id, photo.id)
            now = datetime.now(timezone.utc)
            error_msg = "Failed to queue photo processing: background queue is unavailable. Please try again later."
            for rem_photo, rem_job, _ in pending_enqueues[idx:]:
                rem_photo.processing_status = "failed"
                rem_job.status = "failed"
                rem_job.error_message = error_msg
                rem_job.completed_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=error_msg,
            ) from exc

    return ConfirmUploadsResponse(confirmed=confirmed_items)
