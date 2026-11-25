from __future__ import annotations

import logging
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.celery_app import celery_app
from app.core.config import settings
from app.integrations import r2
from app.integrations.db import SessionLocal
from app.models import ExportJob, Photo

logger = logging.getLogger(__name__)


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


def _mark_export_failed(export_job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(ExportJob, export_job_id)
        if job is not None:
            job.status = "failed"
            job.completed_at = datetime.now(timezone.utc)
            db.commit()


def run_create_export_zip(export_job_id: str) -> dict[str, object]:
    with SessionLocal() as db:
        job = db.get(ExportJob, export_job_id)
        if job is None:
            raise ValueError(f"Export job {export_job_id} not found")
        if job.status == "completed" and job.object_key:
            return {"export_job_id": export_job_id, "status": "completed", "skipped": True}

        job.status = "processing"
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
        _mark_export_failed(export_job_id)
        return {"export_job_id": export_job_id, "status": "failed", "reason": "no_keep_photos"}

    export_key = f"exports/{project_id}/{export_job_id}.zip"
    used_names: set[str] = set()

    with tempfile.TemporaryDirectory() as tmp_dir:
        zip_path = Path(tmp_dir) / f"{export_job_id}.zip"
        with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_STORED) as zf:
            for object_key, filename in photo_entries:
                raw_bytes = r2.download_bytes(object_key)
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
            job.completed_at = datetime.now(timezone.utc)
            db.commit()

    logger.info("Exported %d keep photos to %s", len(photo_entries), export_key)
    return {
        "export_job_id": export_job_id,
        "status": "completed",
        "object_key": export_key,
        "photo_count": len(photo_entries),
    }


@celery_app.task(name="worker.create_export_zip", bind=True, max_retries=settings.max_task_retries)
def create_export_zip(self, export_job_id: str) -> dict[str, object]:
    try:
        return run_create_export_zip(export_job_id)
    except ValueError as exc:
        logger.error("Permanent export error export_job_id=%s: %s", export_job_id, exc)
        _mark_export_failed(export_job_id)
        return {"export_job_id": export_job_id, "status": "failed", "error": str(exc)}
    except Exception as exc:
        retries = self.request.retries
        if retries >= self.max_retries:
            logger.exception("Exhausted export retries export_job_id=%s", export_job_id)
            _mark_export_failed(export_job_id)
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
        raise self.retry(exc=exc, countdown=countdown)
