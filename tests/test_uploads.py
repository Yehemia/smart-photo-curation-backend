from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import apps.api.app.models  # noqa: F401
from apps.api.app.core.database import Base, get_db
from apps.api.app.integrations.celery_client import normalize_broker_url
from apps.api.app.models import Photo, ProcessingJob
from apps.api.main import app


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _create_user_and_project(client: TestClient, email: str) -> tuple[dict[str, str], str]:
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": "password123"})
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    proj = client.post("/api/v1/projects", json={"name": "Batch Shoot"}, headers=headers)
    assert proj.status_code == 201
    return headers, proj.json()["id"]


def test_upload_urls_validation_and_confirm_flow(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, project_id = _create_user_and_project(client, "uploader@example.com")
    other_headers, _ = _create_user_and_project(client, "other@example.com")

    monkeypatch.setattr(
        "apps.api.app.integrations.r2.create_presigned_put_url",
        lambda key, content_type, expires_in=900: f"https://r2.test/{key}?ct={content_type}",
    )

    # Unsupported MIME type must be rejected
    bad_mime = client.post(
        f"/api/v1/projects/{project_id}/photos/upload-urls",
        json={"files": [{"filename": "raw.dng", "mime_type": "image/x-adobe-dng", "file_size": 1000}]},
        headers=headers,
    )
    assert bad_mime.status_code == 422

    # Oversized file must be rejected
    too_big = client.post(
        f"/api/v1/projects/{project_id}/photos/upload-urls",
        json={"files": [{"filename": "huge.jpg", "mime_type": "image/jpeg", "file_size": 100 * 1024 * 1024}]},
        headers=headers,
    )
    assert too_big.status_code == 422

    # Cross-user access must be blocked
    forbidden = client.post(
        f"/api/v1/projects/{project_id}/photos/upload-urls",
        json={"files": [{"filename": "a.jpg", "mime_type": "image/jpeg", "file_size": 2048}]},
        headers=other_headers,
    )
    assert forbidden.status_code == 403

    # Valid batch request
    resp = client.post(
        f"/api/v1/projects/{project_id}/photos/upload-urls",
        json={
            "files": [
                {"filename": "folder/IMG_001.jpg", "mime_type": "image/jpeg", "file_size": 2048},
                {"filename": "IMG_002.webp", "mime_type": "image/webp", "file_size": 4096},
            ]
        },
        headers=headers,
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 2
    assert items[0]["filename"] == "IMG_001.jpg"
    assert items[0]["object_key"].endswith(".jpg")
    assert items[1]["object_key"].endswith(".webp")

    photo_ids = [item["photo_id"] for item in items]

    # Missing file in R2 must reject confirmation without queuing
    monkeypatch.setattr("apps.api.app.integrations.r2.head_object", lambda key: None)
    enqueued: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "apps.api.app.integrations.celery_client.enqueue_process_photo",
        lambda photo_id, job_id, task_id=None: enqueued.append((photo_id, job_id)) or task_id or f"task-{photo_id}",
    )

    missing_confirm = client.post(
        f"/api/v1/projects/{project_id}/photos/confirm-uploads",
        json={"photo_ids": photo_ids},
        headers=headers,
    )
    assert missing_confirm.status_code == 400
    assert enqueued == []
    assert db_session.query(ProcessingJob).count() == 0

    # Objects exist in R2 -> confirm succeeds and enqueues jobs
    monkeypatch.setattr(
        "apps.api.app.integrations.r2.head_object",
        lambda key: {"ContentLength": 2048},
    )
    confirm = client.post(
        f"/api/v1/projects/{project_id}/photos/confirm-uploads",
        json={"photo_ids": photo_ids},
        headers=headers,
    )
    assert confirm.status_code == 200
    confirmed = confirm.json()["confirmed"]
    assert len(confirmed) == 2
    assert all(c["processing_status"] == "queued" for c in confirmed)
    assert len(enqueued) == 2
    assert db_session.query(ProcessingJob).count() == 2

    photos = db_session.query(Photo).all()
    assert all(p.processing_status == "queued" for p in photos)

    # Idempotent re-confirm does not enqueue duplicate tasks
    reconfirm = client.post(
        f"/api/v1/projects/{project_id}/photos/confirm-uploads",
        json={"photo_ids": photo_ids},
        headers=headers,
    )
    assert reconfirm.status_code == 200
    assert len(enqueued) == 2


def test_normalize_upstash_rediss_broker_url() -> None:
    import kombu.transport.redis  # noqa: F401

    assert (
        normalize_broker_url("rediss://default:pass@example.upstash.io:6379")
        == "rediss://default:pass@example.upstash.io:6379?ssl_cert_reqs=CERT_REQUIRED"
    )
    assert (
        normalize_broker_url("rediss://default:pass@example.upstash.io:6379?ssl_cert_reqs=required")
        == "rediss://default:pass@example.upstash.io:6379?ssl_cert_reqs=required"
    )
    assert normalize_broker_url("redis://localhost:6379/0") == "redis://localhost:6379/0"
