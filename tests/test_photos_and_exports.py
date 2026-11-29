from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import apps.api.app.models  # noqa: F401
from apps.api.app.core.database import Base, get_db
from apps.api.app.models import ExportJob, Face, Photo, Prediction, ProcessingJob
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


def _setup_user_and_projects(client: TestClient, email: str) -> tuple[dict[str, str], str, str]:
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": "password123"})
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    p1 = client.post("/api/v1/projects", json={"name": "Wedding"}, headers=headers).json()["id"]
    p2 = client.post("/api/v1/projects", json={"name": "Graduation"}, headers=headers).json()["id"]
    return headers, p1, p2


def test_gallery_filtering_detail_curation_and_reprocess(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "apps.api.app.integrations.r2.create_presigned_get_url",
        lambda key, expires_in=900, download_filename=None: f"https://r2.test/{key}",
    )

    headers_a, proj_1, proj_2 = _setup_user_and_projects(client, "gallery@example.com")
    headers_b, _, _ = _setup_user_and_projects(client, "intruder@example.com")

    # Photo 1 in proj_1: 2 faces (Happy + Neutral), completed, keep, has thumbnail
    p1 = Photo(
        project_id=proj_1,
        object_key=f"originals/{proj_1}/p1.jpg",
        thumbnail_key="thumbnails/p1.webp",
        filename="p1.jpg",
        mime_type="image/jpeg",
        file_size=1000,
        width=1920,
        height=1080,
        processing_status="completed",
        curation_status="keep",
    )
    # Photo 2 in proj_2: 0 faces, completed, pending, no thumbnail yet (fallback to object_key)
    p2 = Photo(
        project_id=proj_2,
        object_key=f"originals/{proj_2}/p2.jpg",
        thumbnail_key=None,
        filename="p2.jpg",
        mime_type="image/jpeg",
        file_size=2000,
        processing_status="completed",
        curation_status="pending",
    )
    # Photo 3 in proj_1: failed, reject
    p3 = Photo(
        project_id=proj_1,
        object_key=f"originals/{proj_1}/p3.jpg",
        thumbnail_key=None,
        filename="p3.jpg",
        mime_type="image/jpeg",
        file_size=3000,
        processing_status="failed",
        curation_status="reject",
    )
    db_session.add_all([p1, p2, p3])
    db_session.flush()

    f1 = Face(
        photo_id=p1.id,
        bbox_x=0.1,
        bbox_y=0.1,
        bbox_width=0.2,
        bbox_height=0.2,
        detection_confidence=0.98,
        detector_version="fd-v1",
    )
    f2 = Face(
        photo_id=p1.id,
        bbox_x=0.5,
        bbox_y=0.2,
        bbox_width=0.2,
        bbox_height=0.2,
        detection_confidence=0.91,
        detector_version="fd-v1",
    )
    db_session.add_all([f1, f2])
    db_session.flush()
    db_session.add_all(
        [
            Prediction(face_id=f1.id, predicted_label="Happy", confidence=0.95, classifier_version="ec-v1"),
            Prediction(face_id=f2.id, predicted_label="Neutral", confidence=0.80, classifier_version="ec-v1"),
            ProcessingJob(photo_id=p1.id, task_id="t1", status="completed", attempts=1),
        ]
    )
    db_session.commit()

    # Cross-project listing + pagination
    all_photos = client.get("/api/v1/photos?page=1&page_size=2", headers=headers_a)
    assert all_photos.status_code == 200
    assert all_photos.json()["total"] == 3
    assert all_photos.json()["total_pages"] == 2
    assert all_photos.json()["has_next"] is True
    assert len(all_photos.json()["items"]) == 2

    # Filter by expression (case-insensitive) must not duplicate p1
    happy = client.get("/api/v1/photos?expression=happy", headers=headers_a)
    assert happy.status_code == 200
    assert happy.json()["total"] == 1
    assert happy.json()["items"][0]["id"] == p1.id
    assert happy.json()["items"][0]["face_count"] == 2
    assert happy.json()["items"][0]["top_expression"] == "Happy"
    assert happy.json()["items"][0]["thumbnail_url"] == "https://r2.test/thumbnails/p1.webp"

    # Invalid expression
    assert client.get("/api/v1/photos?expression=excited", headers=headers_a).status_code == 422

    # has_faces=false (and alias has_face=false)
    no_faces = client.get("/api/v1/photos?has_faces=false&processing_status=completed", headers=headers_a)
    assert no_faces.status_code == 200
    assert no_faces.json()["total"] == 1
    assert no_faces.json()["items"][0]["id"] == p2.id
    assert no_faces.json()["items"][0]["thumbnail_url"] == f"https://r2.test/originals/{proj_2}/p2.jpg"
    assert client.get("/api/v1/photos?has_face=false&processing_status=completed", headers=headers_a).json()["total"] == 1

    # Project-scoped endpoint
    proj_1_photos = client.get(f"/api/v1/projects/{proj_1}/photos?curation_status=keep", headers=headers_a)
    assert proj_1_photos.status_code == 200
    assert proj_1_photos.json()["total"] == 1

    # Photo detail & processing status + cross-user isolation
    assert client.get(f"/api/v1/photos/{p1.id}", headers=headers_b).status_code == 403
    detail = client.get(f"/api/v1/photos/{p1.id}", headers=headers_a)
    assert detail.status_code == 200
    assert detail.json()["original_url"] == f"https://r2.test/originals/{proj_1}/p1.jpg"
    assert detail.json()["face_count"] == 2
    assert detail.json()["latest_job"]["status"] == "completed"

    proc = client.get(f"/api/v1/photos/{p1.id}/processing", headers=headers_a)
    assert proc.status_code == 200
    assert proc.json()["processing_status"] == "completed"
    assert len(proc.json()["jobs"]) == 1

    # Curation update
    cur = client.patch(
        f"/api/v1/photos/{p2.id}/curation",
        json={"curation_status": "keep"},
        headers=headers_a,
    )
    assert cur.status_code == 200
    assert cur.json()["curation_status"] == "keep"

    # Reprocess enqueue
    requeued: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "apps.api.app.integrations.celery_client.enqueue_process_photo",
        lambda photo_id, job_id, task_id=None: requeued.append((photo_id, job_id)) or task_id or "task-reprocess",
    )
    rep = client.post(f"/api/v1/photos/{p3.id}/reprocess", headers=headers_a)
    assert rep.status_code == 200
    assert rep.json()["processing_status"] == "queued"
    assert len(requeued) == 1

    # Cannot reprocess while already queued
    assert client.post(f"/api/v1/photos/{p3.id}/reprocess", headers=headers_a).status_code == 409


def test_export_jobs_lifecycle_and_permissions(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "apps.api.app.integrations.r2.create_presigned_get_url",
        lambda key, expires_in=900, download_filename=None: f"https://r2.test/{key}?dl={download_filename}",
    )
    enqueued_exports: list[str] = []

    def fake_enqueue_export(export_job_id: str) -> str:
        # Must already be committed so a separate worker DB session sees the row immediately
        with Session(db_session.get_bind()) as worker_check_db:
            assert worker_check_db.get(ExportJob, export_job_id) is not None
        enqueued_exports.append(export_job_id)
        return "task-exp"

    monkeypatch.setattr(
        "apps.api.app.integrations.celery_client.enqueue_export_zip",
        fake_enqueue_export,
    )

    headers_a, proj_1, _ = _setup_user_and_projects(client, "exporter@example.com")
    headers_b, _, _ = _setup_user_and_projects(client, "other_exp@example.com")

    # Project without any keep photos cannot export
    empty_exp = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers_a)
    assert empty_exp.status_code == 400
    assert enqueued_exports == []

    keep_photo = Photo(
        project_id=proj_1,
        object_key=f"originals/{proj_1}/k1.jpg",
        filename="k1.jpg",
        mime_type="image/jpeg",
        file_size=500,
        processing_status="completed",
        curation_status="keep",
    )
    db_session.add(keep_photo)
    db_session.commit()

    created = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers_a)
    assert created.status_code == 201
    exp_id = created.json()["id"]
    assert exp_id is not None
    assert created.json()["status"] == "queued"
    assert created.json()["project_name"] == "Wedding"
    assert created.json()["photo_count"] == 1
    assert enqueued_exports == [exp_id]

    # Listing & cross-user isolation
    assert len(client.get(f"/api/v1/exports?project_id={proj_1}", headers=headers_a).json()) == 1
    assert client.get("/api/v1/exports", headers=headers_b).json() == []
    assert client.get(f"/api/v1/exports/{exp_id}", headers=headers_b).status_code == 403

    # Cannot download while queued
    assert client.get(f"/api/v1/exports/{exp_id}/download", headers=headers_a).status_code == 409

    # Mark completed as worker would
    job = db_session.get(ExportJob, exp_id)
    assert job is not None
    job.status = "completed"
    job.object_key = f"exports/{proj_1}/{exp_id}.zip"
    job.completed_at = datetime.now(timezone.utc)
    db_session.commit()

    dl = client.get(f"/api/v1/exports/{exp_id}/download", headers=headers_a)
    assert dl.status_code == 200
    assert f"exports/{proj_1}/{exp_id}.zip" in dl.json()["download_url"]
    assert "Wedding-keep.zip" in dl.json()["download_url"]
    assert "expires_at" in dl.json()

    # Adding another keep photo later must NOT mutate the historical export job's photo_count
    db_session.add(
        Photo(
            project_id=proj_1,
            object_key=f"originals/{proj_1}/k2.jpg",
            filename="k2.jpg",
            mime_type="image/jpeg",
            file_size=600,
            processing_status="completed",
            curation_status="keep",
        )
    )
    db_session.commit()
    exports_after = client.get(f"/api/v1/exports?project_id={proj_1}", headers=headers_a).json()
    assert exports_after[0]["photo_count"] == 1


def test_export_failure_stale_timeout_duplicate_and_enqueue_error(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, proj_1, _ = _setup_user_and_projects(client, "export_errors@example.com")
    db_session.add(
        Photo(
            project_id=proj_1,
            object_key=f"originals/{proj_1}/k1.jpg",
            filename="k1.jpg",
            mime_type="image/jpeg",
            file_size=500,
            processing_status="completed",
            curation_status="keep",
        )
    )
    db_session.commit()

    # 1. Enqueue failure must fail immediately (503) and mark job failed instead of stuck queued
    def broken_enqueue(export_job_id: str) -> str:
        raise RuntimeError("Redis broker unreachable")

    monkeypatch.setattr("apps.api.app.integrations.celery_client.enqueue_export_zip", broken_enqueue)
    failed_create = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers)
    assert failed_create.status_code == 503
    assert "unavailable" in failed_create.json()["detail"].lower()

    listed = client.get(f"/api/v1/exports?project_id={proj_1}", headers=headers).json()
    assert len(listed) == 1
    assert listed[0]["status"] == "failed"
    assert listed[0]["error_message"] is not None
    assert listed[0]["completed_at"] is not None

    # Download on failed job returns 409 with the actual failure message
    dl_failed = client.get(f"/api/v1/exports/{listed[0]['id']}/download", headers=headers)
    assert dl_failed.status_code == 409
    assert dl_failed.json()["detail"] == listed[0]["error_message"]

    # 2. Normal enqueue succeeds; concurrent duplicate export for same project is blocked (409)
    enqueued: list[str] = []
    monkeypatch.setattr(
        "apps.api.app.integrations.celery_client.enqueue_export_zip",
        lambda export_job_id: enqueued.append(export_job_id) or "task-ok",
    )
    created = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers)
    assert created.status_code == 201
    active_id = created.json()["id"]

    dup = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers)
    assert dup.status_code == 409
    assert "already in progress" in dup.json()["detail"].lower()

    # 3. Stale queued/processing job auto-transitions to failed on read & allows retry
    stale_job = db_session.get(ExportJob, active_id)
    assert stale_job is not None
    stale_job.created_at = datetime.now(timezone.utc) - timedelta(seconds=600)
    db_session.commit()

    fetched = client.get(f"/api/v1/exports/{active_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "failed"
    assert "timed out" in fetched.json()["error_message"].lower()

    retry_created = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers)
    assert retry_created.status_code == 201
    assert len(enqueued) == 2


def test_rate_limiting_and_reprocess_enqueue_failure(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers, proj_1, _ = _setup_user_and_projects(client, "ratelimit@example.com")
    photo = Photo(
        project_id=proj_1,
        object_key=f"originals/{proj_1}/p1.jpg",
        filename="p1.jpg",
        mime_type="image/jpeg",
        file_size=500,
        processing_status="failed",
        curation_status="keep",
    )
    db_session.add(photo)
    db_session.commit()

    # Reprocess enqueue failure marks photo + job failed and returns 503
    def broken_photo_enqueue(photo_id: str, job_id: str, task_id: str | None = None) -> str:
        raise RuntimeError("Redis down")

    monkeypatch.setattr("apps.api.app.integrations.celery_client.enqueue_process_photo", broken_photo_enqueue)
    rep = client.post(f"/api/v1/photos/{photo.id}/reprocess", headers=headers)
    assert rep.status_code == 503
    db_session.refresh(photo)
    assert photo.processing_status == "failed"
    latest_job = db_session.query(ProcessingJob).filter_by(photo_id=photo.id).first()
    assert latest_job is not None and latest_job.status == "failed"
    assert latest_job.error_message is not None

    # User-scoped rate limit on POST /exports (5/min): 6th call returns 429 + Retry-After
    monkeypatch.setattr(
        "apps.api.app.integrations.celery_client.enqueue_export_zip",
        lambda export_job_id: "task-exp",
    )
    for _ in range(5):
        resp = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers)
        assert resp.status_code in {201, 409}

    limited = client.post(f"/api/v1/projects/{proj_1}/exports", headers=headers)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
    assert "too many requests" in limited.json()["detail"].lower()

    # IP-scoped rate limit on POST /auth/login (20/min) isolates different IPs
    for _ in range(20):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimit@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": "203.0.113.10"},
        )
        assert resp.status_code == 401

    ip_limited = client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit@example.com", "password": "wrong"},
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert ip_limited.status_code == 429

    other_ip = client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit@example.com", "password": "wrong"},
        headers={"X-Forwarded-For": "203.0.113.11"},
    )
    assert other_ip.status_code == 401
