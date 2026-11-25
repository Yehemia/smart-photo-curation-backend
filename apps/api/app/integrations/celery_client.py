from __future__ import annotations

import ssl
from functools import lru_cache
from typing import Any

import certifi
from celery import Celery

from apps.api.app.core.config import settings


def normalize_broker_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("rediss://") and "ssl_cert_reqs=" not in cleaned:
        sep = "&" if "?" in cleaned else "?"
        return f"{cleaned}{sep}ssl_cert_reqs=CERT_REQUIRED"
    return cleaned


@lru_cache(maxsize=1)
def get_celery_app() -> Celery:
    broker_url = normalize_broker_url(settings.redis_url)
    app = Celery("smart_photo_api_producer", broker=broker_url)
    conf: dict[str, Any] = {
        "task_serializer": "json",
        "accept_content": ["json"],
        "result_serializer": "json",
        "broker_connection_retry_on_startup": True,
        "broker_pool_limit": 1,
        "broker_connection_timeout": 5,
    }
    if broker_url.startswith("rediss://"):
        conf["broker_use_ssl"] = {
            "ssl_cert_reqs": ssl.CERT_REQUIRED,
            "ssl_ca_certs": certifi.where(),
        }
    app.conf.update(**conf)
    return app


def enqueue_process_photo(photo_id: str, job_id: str, task_id: str | None = None) -> str:
    result = get_celery_app().send_task(
        "worker.process_photo",
        kwargs={"photo_id": photo_id, "job_id": job_id},
        task_id=task_id,
    )
    return str(result.id)


def enqueue_export_zip(export_job_id: str, task_id: str | None = None) -> str:
    result = get_celery_app().send_task(
        "worker.create_export_zip",
        kwargs={"export_job_id": export_job_id},
        task_id=task_id,
    )
    return str(result.id)
