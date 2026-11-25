from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import apps.api.app.models  # noqa: F401
from apps.api.app.core.database import Base, get_db
from apps.api.app.models import Face, Photo, Prediction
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


def _register_and_headers(client: TestClient, email: str, password: str = "secret1234") -> dict[str, str]:
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_auth_register_login_and_me(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "Photographer@Example.com", "password": "password123"},
    )
    assert reg.status_code == 201
    body = reg.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "photographer@example.com"

    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "photographer@example.com", "password": "password123"},
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "photographer@example.com", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "photographer@example.com", "password": "password123"},
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "photographer@example.com"

    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.token.here"}).status_code == 401


def test_projects_crud_stats_and_user_isolation(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deleted_keys: list[str] = []
    monkeypatch.setattr("apps.api.app.integrations.r2.delete_objects", lambda keys: deleted_keys.extend(keys))

    headers_a = _register_and_headers(client, "usera@example.com")
    headers_b = _register_and_headers(client, "userb@example.com")

    created = client.post(
        "/api/v1/projects",
        json={"name": "  Wisuda Mei  ", "description": "Sesi indoor"},
        headers=headers_a,
    )
    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Wisuda Mei"
    assert project["stats"]["total_photos"] == 0
    project_id = project["id"]

    # Seed photo + face + prediction to verify aggregated stats
    photo = Photo(
        project_id=project_id,
        object_key=f"originals/{project_id}/p1.jpg",
        thumbnail_key="thumbnails/p1.webp",
        filename="p1.jpg",
        mime_type="image/jpeg",
        file_size=1024,
        processing_status="completed",
        curation_status="keep",
    )
    db_session.add(photo)
    db_session.flush()
    face = Face(
        photo_id=photo.id,
        bbox_x=0.1,
        bbox_y=0.1,
        bbox_width=0.2,
        bbox_height=0.2,
        detection_confidence=0.99,
        detector_version="v1",
    )
    db_session.add(face)
    db_session.flush()
    db_session.add(
        Prediction(
            face_id=face.id,
            predicted_label="Happy",
            confidence=0.91,
            classifier_version="v1",
        )
    )
    db_session.commit()

    listed_a = client.get("/api/v1/projects", headers=headers_a)
    assert listed_a.status_code == 200
    assert len(listed_a.json()) == 1
    assert listed_a.json()[0]["stats"]["total_photos"] == 1
    assert listed_a.json()[0]["stats"]["completed"] == 1
    assert listed_a.json()[0]["stats"]["keep"] == 1

    # User B cannot see or mutate User A's project
    assert client.get("/api/v1/projects", headers=headers_b).json() == []
    assert client.get(f"/api/v1/projects/{project_id}", headers=headers_b).status_code == 403
    assert client.patch(f"/api/v1/projects/{project_id}", json={"name": "Hack"}, headers=headers_b).status_code == 403
    assert client.delete(f"/api/v1/projects/{project_id}", headers=headers_b).status_code == 403

    detail = client.get(f"/api/v1/projects/{project_id}", headers=headers_a)
    assert detail.status_code == 200
    assert detail.json()["expression_counts"] == {"Happy": 1}

    updated = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"name": "Wisuda Mei Updated", "description": None},
        headers=headers_a,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Wisuda Mei Updated"
    assert updated.json()["description"] is None

    deleted = client.delete(f"/api/v1/projects/{project_id}", headers=headers_a)
    assert deleted.status_code == 204
    assert sorted(deleted_keys) == sorted([f"originals/{project_id}/p1.jpg", "thumbnails/p1.webp"])
    assert client.get(f"/api/v1/projects/{project_id}", headers=headers_a).status_code == 404
