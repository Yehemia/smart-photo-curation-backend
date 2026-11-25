from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

import apps.api.app.models  # noqa: F401
from pymysql.err import OperationalError as PyMySQLOperationalError
from apps.api.app.core.database import Base, _connect_with_retry
from apps.api.app.models import (
    ExportJob,
    Face,
    Photo,
    Prediction,
    ProcessingJob,
    Project,
    User,
)


def _sqlite_session() -> Session:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return Session(engine)


def test_all_seven_tables_registered() -> None:
    expected = {
        "users",
        "projects",
        "photos",
        "faces",
        "predictions",
        "processing_jobs",
        "export_jobs",
    }
    assert expected.issubset(Base.metadata.tables.keys())


def test_model_relationships_and_cascade_delete() -> None:
    with _sqlite_session() as db:
        user = User(email="photog@example.com", password_hash="hashed")
        db.add(user)
        db.flush()

        project = Project(user_id=user.id, name="Wisuda 2026", description="Sesi pagi")
        db.add(project)
        db.flush()

        photo = Photo(
            project_id=project.id,
            object_key=f"originals/{project.id}/p1.jpg",
            filename="IMG_001.jpg",
            mime_type="image/jpeg",
            file_size=1_234_567,
        )
        db.add(photo)
        db.flush()

        assert photo.processing_status == "uploading"
        assert photo.curation_status == "pending"
        assert photo.thumbnail_key is None

        face = Face(
            photo_id=photo.id,
            bbox_x=0.1,
            bbox_y=0.2,
            bbox_width=0.3,
            bbox_height=0.4,
            detection_confidence=0.95,
            detector_version="face-detector-v1.0.0",
        )
        db.add(face)
        db.flush()

        pred = Prediction(
            face_id=face.id,
            predicted_label="Happy",
            confidence=0.92,
            probabilities={"Happy": 0.92, "Neutral": 0.08},
            classifier_version="expression-classifier-v1.0.0",
        )
        job = ProcessingJob(photo_id=photo.id, task_id="task-1", status="queued")
        export_job = ExportJob(project_id=project.id, status="queued")
        db.add_all([pred, job, export_job])
        db.commit()

        assert len(project.photos) == 1
        assert len(photo.faces) == 1
        assert len(face.predictions) == 1
        assert len(photo.processing_jobs) == 1
        assert len(project.export_jobs) == 1

        db.delete(project)
        db.commit()

        assert db.query(Project).count() == 0
        assert db.query(Photo).count() == 0
        assert db.query(Face).count() == 0
        assert db.query(Prediction).count() == 0
        assert db.query(ProcessingJob).count() == 0
        assert db.query(ExportJob).count() == 0


def test_connect_with_retry_handles_transient_mysql_wakeup() -> None:
    attempts = 0

    def flaky_connect() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise PyMySQLOperationalError(2013, "Lost connection to MySQL server during query")
        return "conn-ok"

    assert _connect_with_retry(flaky_connect, (), {}, max_attempts=3, backoff_seconds=0.0) == "conn-ok"
    assert attempts == 3
