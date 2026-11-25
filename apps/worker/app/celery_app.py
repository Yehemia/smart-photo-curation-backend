import os
import ssl
from typing import Any

import certifi
from celery import Celery
from celery.signals import worker_process_init


def _normalize_broker_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("rediss://") and "ssl_cert_reqs=" not in cleaned:
        sep = "&" if "?" in cleaned else "?"
        return f"{cleaned}{sep}ssl_cert_reqs=CERT_REQUIRED"
    return cleaned


REDIS_URL = _normalize_broker_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))

celery_app = Celery(
    "smart_photo_worker",
    broker=REDIS_URL,
    include=[
        "app.tasks.health",
        "app.tasks.process_photo",
        "app.tasks.export_zip",
    ],
)

_conf: dict[str, Any] = {
    "task_serializer": "json",
    "accept_content": ["json"],
    "result_serializer": "json",
    "task_acks_late": True,
    "worker_prefetch_multiplier": 1,
    "broker_connection_retry_on_startup": True,
}
if REDIS_URL.startswith("rediss://"):
    _conf["broker_use_ssl"] = {
        "ssl_cert_reqs": ssl.CERT_REQUIRED,
        "ssl_ca_certs": certifi.where(),
    }
celery_app.conf.update(**_conf)


@worker_process_init.connect
def preload_ml_models(**_kwargs: object) -> None:
    from app.ml.model_loader import get_model_bundle

    get_model_bundle()
