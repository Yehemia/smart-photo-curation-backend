from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from apps.api.app.integrations import celery_client, r2
from apps.api.app.models.face import Face
from apps.api.app.models.photo import Photo
from apps.api.app.models.prediction import Prediction
from apps.api.app.models.processing_job import ProcessingJob
from apps.api.app.repositories import photo_repository
from apps.api.app.schemas.photo import (
    CurationUpdateRequest,
    CurationUpdateResponse,
    FaceSummaryResponse,
    PhotoDetailResponse,
    PhotoListItem,
    PhotoListResponse,
    PhotoProcessingStatusResponse,
    PredictionResponse,
    ProcessingJobResponse,
    ReprocessResponse,
    normalize_expression_label,
)
from apps.api.app.services import project_service

logger = logging.getLogger(__name__)


def _get_owned_photo(db: Session, photo_id: str, user_id: str) -> Photo:
    photo = photo_repository.get_photo_with_project(db, photo_id)
    if photo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    if photo.project.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this photo",
        )
    return photo


def _latest_prediction(face: Face) -> Prediction | None:
    if not face.predictions:
        return None
    return max(face.predictions, key=lambda p: p.created_at)


def _serialize_faces(faces: list[Face]) -> list[FaceSummaryResponse]:
    result: list[FaceSummaryResponse] = []
    for face in faces:
        latest = _latest_prediction(face)
        result.append(
            FaceSummaryResponse(
                id=face.id,
                bbox_x=face.bbox_x,
                bbox_y=face.bbox_y,
                bbox_width=face.bbox_width,
                bbox_height=face.bbox_height,
                detection_confidence=face.detection_confidence,
                detector_version=face.detector_version,
                prediction=PredictionResponse.model_validate(latest) if latest else None,
            )
        )
    return result


def _signed_url(key: str | None) -> str | None:
    if not key:
        return None
    return r2.create_presigned_get_url(key)


def _sorted_jobs(jobs: list[ProcessingJob]) -> list[ProcessingJobResponse]:
    ordered = sorted(jobs, key=lambda j: j.created_at, reverse=True)
    return [ProcessingJobResponse.model_validate(j) for j in ordered]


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
) -> PhotoListResponse:
    if project_id is not None:
        project_service.get_owned_project(db, project_id, user_id)

    try:
        normalized_expr = normalize_expression_label(expression)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    photos, total = photo_repository.list_photos(
        db,
        user_id=user_id,
        project_id=project_id,
        expression=normalized_expr,
        curation_status=curation_status,
        processing_status=processing_status,
        has_faces=has_faces,
        page=page,
        page_size=page_size,
    )

    items: list[PhotoListItem] = []
    for photo in photos:
        faces = _serialize_faces(photo.faces)
        predictions = [f.prediction for f in faces if f.prediction is not None]
        top_pred = max(predictions, key=lambda p: p.confidence) if predictions else None
        expressions = list(dict.fromkeys(p.predicted_label for p in predictions))

        preview_key = photo.thumbnail_key or photo.object_key
        items.append(
            PhotoListItem(
                id=photo.id,
                project_id=photo.project_id,
                filename=photo.filename,
                mime_type=photo.mime_type,
                file_size=photo.file_size,
                width=photo.width,
                height=photo.height,
                processing_status=photo.processing_status,
                curation_status=photo.curation_status,
                created_at=photo.created_at,
                thumbnail_url=_signed_url(preview_key),
                face_count=len(faces),
                top_expression=top_pred.predicted_label if top_pred else None,
                top_confidence=top_pred.confidence if top_pred else None,
                expressions=expressions,
                faces=faces,
            )
        )

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return PhotoListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
    )


def get_photo_detail(db: Session, photo_id: str, user_id: str) -> PhotoDetailResponse:
    photo = _get_owned_photo(db, photo_id, user_id)
    faces = _serialize_faces(photo.faces)
    jobs = _sorted_jobs(photo.processing_jobs)
    return PhotoDetailResponse(
        id=photo.id,
        project_id=photo.project_id,
        filename=photo.filename,
        mime_type=photo.mime_type,
        file_size=photo.file_size,
        width=photo.width,
        height=photo.height,
        processing_status=photo.processing_status,
        curation_status=photo.curation_status,
        created_at=photo.created_at,
        original_url=_signed_url(photo.object_key),
        thumbnail_url=_signed_url(photo.thumbnail_key),
        face_count=len(faces),
        faces=faces,
        latest_job=jobs[0] if jobs else None,
    )


def get_photo_processing_status(
    db: Session,
    photo_id: str,
    user_id: str,
) -> PhotoProcessingStatusResponse:
    photo = _get_owned_photo(db, photo_id, user_id)
    jobs = _sorted_jobs(photo.processing_jobs)
    return PhotoProcessingStatusResponse(
        photo_id=photo.id,
        processing_status=photo.processing_status,
        latest_job=jobs[0] if jobs else None,
        jobs=jobs,
    )


def update_curation_status(
    db: Session,
    photo_id: str,
    user_id: str,
    payload: CurationUpdateRequest,
) -> CurationUpdateResponse:
    photo = _get_owned_photo(db, photo_id, user_id)
    photo.curation_status = payload.curation_status
    db.commit()
    return CurationUpdateResponse(
        photo_id=photo.id,
        curation_status=payload.curation_status,
    )


def reprocess_photo(db: Session, photo_id: str, user_id: str) -> ReprocessResponse:
    photo = _get_owned_photo(db, photo_id, user_id)
    if photo.processing_status in {"uploading", "queued", "processing"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reprocess photo while status is '{photo.processing_status}'",
        )

    job = photo_repository.create_processing_job(db, photo)
    task_id = str(uuid.uuid4())
    job.task_id = task_id
    photo.processing_status = "queued"
    db.commit()
    try:
        celery_client.enqueue_process_photo(photo_id=photo.id, job_id=job.id, task_id=task_id)
    except Exception as exc:
        logger.exception("Failed to enqueue reprocess job %s for photo %s", job.id, photo.id)
        now = datetime.now(timezone.utc)
        photo.processing_status = "failed"
        job.status = "failed"
        job.error_message = "Failed to queue photo processing: background queue is unavailable. Please try again later."
        job.completed_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=job.error_message,
        ) from exc
    return ReprocessResponse(
        photo_id=photo.id,
        job_id=job.id,
        task_id=task_id,
        processing_status=photo.processing_status,
    )
