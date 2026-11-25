import os

from celery import Celery
from celery.signals import worker_process_init

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "smart_photo_worker",
    broker=REDIS_URL,
    include=[
        "app.tasks.health",
        "app.tasks.process_photo",
        "app.tasks.export_zip",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)


@worker_process_init.connect
def preload_ml_models(**_kwargs: object) -> None:
    from app.ml.model_loader import get_model_bundle

    get_model_bundle()
