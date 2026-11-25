from __future__ import annotations

from functools import lru_cache

from celery import Celery

from apps.api.app.core.config import settings


@lru_cache(maxsize=1)
def get_celery_app() -> Celery:
    app = Celery("smart_photo_api_producer", broker=settings.redis_url)
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        broker_connection_retry_on_startup=True,
    )
    return app


def enqueue_process_photo(photo_id: str, job_id: str) -> str:
    result = get_celery_app().send_task(
        "worker.process_photo",
        kwargs={"photo_id": photo_id, "job_id": job_id},
    )
    return str(result.id)


def enqueue_export_zip(export_job_id: str) -> str:
    result = get_celery_app().send_task(
        "worker.create_export_zip",
        kwargs={"export_job_id": export_job_id},
    )
    return str(result.id)
