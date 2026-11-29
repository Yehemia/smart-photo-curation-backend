from __future__ import annotations

import logging
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from botocore.exceptions import ClientError
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select

from app.celery_app import celery_app
from app.core.config import settings
from app.integrations import r2
from app.integrations.db import SessionLocal
from app.models import ExportJob, Photo

logger = logging.getLogger(__name__)


def _is_permanent_r2_error(exc: ClientError) -> bool:
    code = str(exc.response.get("Error", {}).get("Code", ""))
    status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in {"404", "NoSuchKey", "NotFound"} or status_code == 404


def _unique_archive_name(filename: str, used_names: set[str]) -> str:
    clean = Path(filename).name or "photo.jpg"
    if clean not in used_names:
        used_names.add(clean)
        return clean

    stem = Path(clean).stem
    suffix = Path(clean).suffix
    counter = 2
    while True:
        candidate = f"{stem} ({counter}){suffix}"
        if candidate not in used_names:
            used_names.add(candidate)
            return candidate
        counter += 1


def _mark_export_failed(export_job_id: str, error_message: str) -> None:
    with SessionLocal() as db:
        job = db.get(ExportJob, export_job_id)
        if job is not None:
            job.status = "failed"
            job.error_message = error_message[:2000]
            job.completed_at = datetime.now(timezone.utc)
            db.commit()


def run_create_export_zip(export_job_id: str) -> dict[str, object]:
    with SessionLocal() as db:
        job = db.get(ExportJob, export_job_id)
        if job is None:
            raise ValueError(f"Export job {export_job_id} not found")
        if job.status == "completed" and job.object_key:
            return {"export_job_id": export_job_id, "status": "completed", "skipped": True}
        if job.status == "failed":
            return {"export_job_id": export_job_id, "status": "failed", "skipped": True}

        job.status = "processing"
        job.error_message = None
        db.commit()

        keep_photos = list(
            db.scalars(
                select(Photo)
                .where(Photo.project_id == job.project_id, Photo.curation_status == "keep")
                .order_by(Photo.created_at.asc(), Photo.id.asc())
            ).all()
        )
        project_id = job.project_id
        photo_entries = [(p.object_key, p.filename) for p in keep_photos]

    if not photo_entries:
        reason = "No photos marked as Keep were found for this project."
        _mark_export_failed(export_job_id, reason)
        return {"export_job_id": export_job_id, "status": "failed", "reason": "no_keep_photos", "error": reason}

    export_key = f"exports/{project_id}/{export_job_id}.zip"
    used_names: set[str] = set()

    with tempfile.TemporaryDirectory() as tmp_dir:
        zip_path = Path(tmp_dir) / f"{export_job_id}.zip"
        with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_STORED) as zf:
            for object_key, filename in photo_entries:
                try:
                    raw_bytes = r2.download_bytes(object_key)
                except ClientError as exc:
                    if _is_permanent_r2_error(exc):
                        raise ValueError(f"Source photo '{filename}' is missing from storage.") from exc
                    raise
                arcname = _unique_archive_name(filename, used_names)
                zf.writestr(arcname, raw_bytes)
                del raw_bytes

        r2.upload_file(export_key, str(zip_path), content_type="application/zip")

    with SessionLocal() as db:
        job = db.get(ExportJob, export_job_id)
        if job is not None:
            job.object_key = export_key
            job.photo_count = len(photo_entries)
            job.status = "completed"
            job.error_message = None
            job.completed_at = datetime.now(timezone.utc)
            db.commit()

    logger.info("Exported %d keep photos to %s", len(photo_entries), export_key)
    return {
        "export_job_id": export_job_id,
        "status": "completed",
        "object_key": export_key,
        "photo_count": len(photo_entries),
    }


@celery_app.task(
    name="worker.create_export_zip",
    bind=True,
    max_retries=settings.max_task_retries,
    soft_time_limit=settings.export_task_soft_time_limit,
    time_limit=settings.export_task_time_limit,
)
def create_export_zip(self, export_job_id: str) -> dict[str, object]:
    try:
        return run_create_export_zip(export_job_id)
    except SoftTimeLimitExceeded:
        reason = "Export timed out while generating the ZIP archive. Please try again."
        logger.error("Export timed out export_job_id=%s", export_job_id)
        _mark_export_failed(export_job_id, reason)
        return {"export_job_id": export_job_id, "status": "failed", "error": reason}
    except ValueError as exc:
        logger.error("Permanent export error export_job_id=%s: %s", export_job_id, exc)
        _mark_export_failed(export_job_id, str(exc))
        return {"export_job_id": export_job_id, "status": "failed", "error": str(exc)}
    except Exception as exc:
        retries = self.request.retries
        if retries >= self.max_retries:
            logger.exception("Exhausted export retries export_job_id=%s", export_job_id)
            _mark_export_failed(export_job_id, f"Failed to generate ZIP archive: {exc}")
            raise

        countdown = min(60, 5 * (2**retries))
        logger.warning(
            "Transient export error export_job_id=%s (retry %d/%d in %ds): %s",
            export_job_id,
            retries + 1,
            self.max_retries,
            countdown,
            exc,
        )
        try:
            with SessionLocal() as db:
                job = db.get(ExportJob, export_job_id)
                if job is not None:
                    job.status = "queued"
                    job.error_message = str(exc)[:2000]
                    db.commit()
        except Exception:  # noqa: BLE001
            logger.exception("Failed to record transient export error export_job_id=%s", export_job_id)
        raise self.retry(exc=exc, countdown=countdown)
