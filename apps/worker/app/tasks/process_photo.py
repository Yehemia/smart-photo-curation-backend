from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from botocore.exceptions import ClientError
from sqlalchemy import select

from app.celery_app import celery_app
from app.core.config import settings
from app.integrations import r2
from app.integrations.db import SessionLocal
from app.ml.classifier import classify_faces
from app.ml.detector import detect_faces
from app.ml.model_loader import get_model_bundle
from app.models import Face, Photo, Prediction, ProcessingJob
from app.services.thumbnail_service import (
    PermanentProcessingError,
    decode_oriented_rgb,
    generate_webp_thumbnail,
    rgb_pil_to_bgr_array,
)

logger = logging.getLogger(__name__)


def _is_permanent_r2_error(exc: ClientError) -> bool:
    code = str(exc.response.get("Error", {}).get("Code", ""))
    status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in {"404", "NoSuchKey", "NotFound"} or status_code == 404


def _mark_failed(photo_id: str, job_id: str | None, error_message: str) -> None:
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        photo = db.get(Photo, photo_id)
        if photo is not None:
            photo.processing_status = "failed"
        if job_id is not None:
            job = db.get(ProcessingJob, job_id)
            if job is not None:
                job.status = "failed"
                job.error_message = error_message[:2000]
                job.completed_at = now
        db.commit()


def run_process_photo(photo_id: str, job_id: str | None = None) -> dict[str, object]:
    started_at = time.perf_counter()
    with SessionLocal() as db:
        photo = db.get(Photo, photo_id)
        if photo is None:
            raise PermanentProcessingError(f"Photo {photo_id} not found")

        job = db.get(ProcessingJob, job_id) if job_id else None
        if job is not None and job.status == "completed":
            return {"photo_id": photo_id, "job_id": job_id, "status": "completed", "skipped": True}

        photo.processing_status = "processing"
        if job is not None:
            job.status = "processing"
            job.attempts = (job.attempts or 0) + 1
            job.error_message = None
        db.commit()
        object_key = photo.object_key

    try:
        raw_bytes = r2.download_bytes(object_key)
    except ClientError as exc:
        if _is_permanent_r2_error(exc):
            raise PermanentProcessingError(f"Original object missing in R2: {object_key}") from exc
        raise

    rgb_image, width, height = decode_oriented_rgb(raw_bytes)
    del raw_bytes

    thumbnail_key = f"thumbnails/{photo_id}.webp"
    webp_bytes = generate_webp_thumbnail(
        rgb_image,
        max_size=settings.thumbnail_max_size,
        quality=settings.thumbnail_quality,
    )
    r2.upload_bytes(thumbnail_key, webp_bytes, content_type="image/webp")
    del webp_bytes

    image_bgr = rgb_pil_to_bgr_array(rgb_image)
    rgb_image.close()
    del rgb_image

    bundle = get_model_bundle()
    detected_faces = detect_faces(image_bgr, bundle)
    expressions = classify_faces(image_bgr, detected_faces, bundle) if detected_faces else []
    del image_bgr

    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        photo = db.get(Photo, photo_id)
        if photo is None:
            raise PermanentProcessingError(f"Photo {photo_id} disappeared during processing")

        # Replace previous detections atomically for idempotent retries & reprocessing
        existing_faces = list(db.scalars(select(Face).where(Face.photo_id == photo.id)).all())
        for old_face in existing_faces:
            db.delete(old_face)
        db.flush()

        for det, expr in zip(detected_faces, expressions):
            face = Face(
                photo_id=photo.id,
                bbox_x=det.bbox_x,
                bbox_y=det.bbox_y,
                bbox_width=det.bbox_width,
                bbox_height=det.bbox_height,
                detection_confidence=det.detection_confidence,
                detector_version=det.detector_version,
            )
            db.add(face)
            db.flush()

            db.add(
                Prediction(
                    face_id=face.id,
                    predicted_label=expr.predicted_label,
                    confidence=expr.confidence,
                    probabilities=expr.probabilities,
                    classifier_version=expr.classifier_version,
                )
            )

        photo.thumbnail_key = thumbnail_key
        photo.width = width
        photo.height = height
        photo.processing_status = "completed"

        if job_id is not None:
            job = db.get(ProcessingJob, job_id)
            if job is not None:
                job.status = "completed"
                job.error_message = None
                job.completed_at = now

        db.commit()

    elapsed_ms = round((time.perf_counter() - started_at) * 1000.0, 1)
    logger.info(
        "Processed photo_id=%s faces=%d elapsed_ms=%.1f detector=%s classifier=%s",
        photo_id,
        len(detected_faces),
        elapsed_ms,
        bundle.detector_version,
        bundle.classifier_version,
    )
    return {
        "photo_id": photo_id,
        "job_id": job_id,
        "status": "completed",
        "faces_detected": len(detected_faces),
        "elapsed_ms": elapsed_ms,
    }


@celery_app.task(name="worker.process_photo", bind=True, max_retries=settings.max_task_retries)
def process_photo(self, photo_id: str, job_id: str | None = None) -> dict[str, object]:
    try:
        return run_process_photo(photo_id=photo_id, job_id=job_id)
    except PermanentProcessingError as exc:
        logger.error("Permanent error processing photo_id=%s: %s", photo_id, exc)
        _mark_failed(photo_id, job_id, str(exc))
        return {"photo_id": photo_id, "job_id": job_id, "status": "failed", "error": str(exc)}
    except Exception as exc:
        retries = self.request.retries
        if retries >= self.max_retries:
            logger.exception("Exhausted retries for photo_id=%s", photo_id)
            _mark_failed(photo_id, job_id, str(exc))
            raise

        countdown = min(60, 5 * (2**retries))
        logger.warning(
            "Transient error processing photo_id=%s (retry %d/%d in %ds): %s",
            photo_id,
            retries + 1,
            self.max_retries,
            countdown,
            exc,
        )
        with SessionLocal() as db:
            photo = db.get(Photo, photo_id)
            if photo is not None:
                photo.processing_status = "queued"
            if job_id is not None:
                job = db.get(ProcessingJob, job_id)
                if job is not None:
                    job.status = "queued"
                    job.error_message = str(exc)[:2000]
            db.commit()
        raise self.retry(exc=exc, countdown=countdown)
