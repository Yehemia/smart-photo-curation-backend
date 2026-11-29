from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from app.integrations.db import Base  # noqa: E402
from app.ml.classifier import classify_faces  # noqa: E402
from app.ml.detector import DetectedFace, detect_faces  # noqa: E402
from app.ml.model_loader import ensure_model_file, get_model_bundle  # noqa: E402
from app.models import ExportJob, Face, Photo, Prediction, ProcessingJob  # noqa: E402
from app.services.thumbnail_service import (  # noqa: E402
    PermanentProcessingError,
    decode_oriented_rgb,
    generate_webp_thumbnail,
    rgb_pil_to_bgr_array,
)
from app.tasks import export_zip, process_photo  # noqa: E402


def _make_jpeg_bytes(width: int = 800, height: int = 600, color: tuple[int, int, int] = (200, 180, 160)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


@pytest.fixture()
def worker_db(monkeypatch: pytest.MonkeyPatch):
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
    monkeypatch.setattr(process_photo, "SessionLocal", TestingSession)
    monkeypatch.setattr(export_zip, "SessionLocal", TestingSession)
    try:
        yield TestingSession
    finally:
        engine.dispose()


def test_real_onnx_models_load_and_run_cpu() -> None:
    bundle = get_model_bundle()
    assert bundle.detector_version == "retinaface-v1.0.0"
    assert bundle.classifier_version == "exp17_cross_paradigm_meta_ensemble-v1.1.0"
    assert set(bundle.id_to_label.values()) == {
        "Angry",
        "Disgust",
        "Fear",
        "Happy",
        "Neutral",
        "Sad",
        "Surprise",
    }

    # Solid image -> 0 faces
    blank_bgr = np.full((320, 480, 3), 128, dtype=np.uint8)
    assert detect_faces(blank_bgr, bundle) == []

    # Direct batched classifier inference on 2 synthetic crops
    rng = np.random.default_rng(42)
    noise_bgr = rng.integers(0, 256, size=(240, 320, 3), dtype=np.uint8)
    fake_faces = [
        DetectedFace(0.1, 0.1, 0.3, 0.4, 0.99, bundle.detector_version),
        DetectedFace(0.5, 0.2, 0.25, 0.25, 0.95, bundle.detector_version),
    ]
    preds = classify_faces(noise_bgr, fake_faces, bundle)
    assert len(preds) == 2
    for pred in preds:
        assert pred.predicted_label in set(bundle.id_to_label.values())
        assert 0.0 <= pred.confidence <= 1.0
        assert abs(sum(pred.probabilities.values()) - 1.0) < 1e-2


def test_thumbnail_service_webp_and_corrupt_handling() -> None:
    raw = _make_jpeg_bytes(1600, 1200)
    rgb, w, h = decode_oriented_rgb(raw)
    assert (w, h) == (1600, 1200)

    webp = generate_webp_thumbnail(rgb, max_size=512, quality=80)
    with Image.open(io.BytesIO(webp)) as thumb:
        assert thumb.format == "WEBP"
        assert max(thumb.size) == 512

    bgr = rgb_pil_to_bgr_array(rgb)
    assert bgr.shape == (1200, 1600, 3)

    with pytest.raises(PermanentProcessingError):
        decode_oriented_rgb(b"not-an-image")


def test_process_photo_single_download_idempotency_and_corrupt_fail(
    worker_db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_jpg = _make_jpeg_bytes(640, 480)
    storage: dict[str, bytes] = {"originals/proj1/p1.jpg": raw_jpg, "originals/proj1/bad.jpg": b"corrupt"}
    downloads: list[str] = []

    monkeypatch.setattr(process_photo.r2, "download_bytes", lambda key: downloads.append(key) or storage[key])
    monkeypatch.setattr(
        process_photo.r2,
        "upload_bytes",
        lambda key, data, content_type: storage.__setitem__(key, data),
    )

    with worker_db() as db:
        p1 = Photo(
            id="p1",
            project_id="proj1",
            object_key="originals/proj1/p1.jpg",
            filename="p1.jpg",
            mime_type="image/jpeg",
            file_size=len(raw_jpg),
            processing_status="queued",
            curation_status="keep",
        )
        p_bad = Photo(
            id="p_bad",
            project_id="proj1",
            object_key="originals/proj1/bad.jpg",
            filename="bad.jpg",
            mime_type="image/jpeg",
            file_size=7,
            processing_status="queued",
            curation_status="pending",
        )
        j1 = ProcessingJob(id="j1", photo_id="p1", status="queued")
        j2 = ProcessingJob(id="j2", photo_id="p1", status="queued")
        j_bad = ProcessingJob(id="j_bad", photo_id="p_bad", status="queued")
        db.add_all([p1, p_bad, j1, j2, j_bad])
        db.commit()

    # First run with mocked 2 detected faces
    monkeypatch.setattr(
        process_photo,
        "detect_faces",
        lambda img, bundle: [
            DetectedFace(0.1, 0.1, 0.2, 0.2, 0.95, "retinaface-v1.0.0"),
            DetectedFace(0.5, 0.2, 0.2, 0.2, 0.92, "retinaface-v1.0.0"),
        ],
    )
    res1 = process_photo.run_process_photo("p1", "j1")
    assert res1["status"] == "completed"
    assert res1["faces_detected"] == 2
    assert downloads == ["originals/proj1/p1.jpg"]
    assert "thumbnails/p1.webp" in storage

    with worker_db() as db:
        p = db.get(Photo, "p1")
        assert p is not None
        assert p.processing_status == "completed"
        assert p.curation_status == "keep"  # never altered by AI
        assert p.width == 640 and p.height == 480
        assert db.query(Face).filter_by(photo_id="p1").count() == 2
        assert db.query(Prediction).count() == 2

    # Reprocess with 1 face -> replaces previous 2 faces atomically
    monkeypatch.setattr(
        process_photo,
        "detect_faces",
        lambda img, bundle: [DetectedFace(0.2, 0.2, 0.3, 0.3, 0.97, "retinaface-v1.0.0")],
    )
    res2 = process_photo.run_process_photo("p1", "j2")
    assert res2["faces_detected"] == 1
    with worker_db() as db:
        assert db.query(Face).filter_by(photo_id="p1").count() == 1
        assert db.query(Prediction).count() == 1

    # Permanent error on corrupt file marks failed without retry
    bad_res = process_photo.process_photo.run("p_bad", "j_bad")
    assert bad_res["status"] == "failed"
    with worker_db() as db:
        assert db.get(Photo, "p_bad").processing_status == "failed"
        job = db.get(ProcessingJob, "j_bad")
        assert job.status == "failed"
        assert job.error_message is not None


def test_export_zip_bundles_keep_originals_and_handles_duplicate_names(
    worker_db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage: dict[str, bytes] = {
        "originals/proj1/a.jpg": b"ORIG_A",
        "originals/proj1/b.jpg": b"ORIG_B",
        "originals/proj1/c.jpg": b"ORIG_C_REJECTED",
    }
    uploaded_zips: dict[str, bytes] = {}

    monkeypatch.setattr(export_zip.r2, "download_bytes", lambda key: storage[key])
    monkeypatch.setattr(
        export_zip.r2,
        "upload_file",
        lambda key, path, content_type: uploaded_zips.__setitem__(key, Path(path).read_bytes()),
    )

    with worker_db() as db:
        db.add_all(
            [
                Photo(
                    id="a",
                    project_id="proj1",
                    object_key="originals/proj1/a.jpg",
                    filename="IMG_001.jpg",
                    mime_type="image/jpeg",
                    file_size=6,
                    curation_status="keep",
                    processing_status="completed",
                ),
                Photo(
                    id="b",
                    project_id="proj1",
                    object_key="originals/proj1/b.jpg",
                    filename="IMG_001.jpg",  # duplicate filename
                    mime_type="image/jpeg",
                    file_size=6,
                    curation_status="keep",
                    processing_status="completed",
                ),
                Photo(
                    id="c",
                    project_id="proj1",
                    object_key="originals/proj1/c.jpg",
                    filename="IMG_002.jpg",
                    mime_type="image/jpeg",
                    file_size=15,
                    curation_status="reject",
                    processing_status="completed",
                ),
                ExportJob(id="exp1", project_id="proj1", status="queued"),
            ]
        )
        db.commit()

    res = export_zip.run_create_export_zip("exp1")
    assert res["status"] == "completed"
    assert res["photo_count"] == 2

    zip_key = "exports/proj1/exp1.zip"
    assert zip_key in uploaded_zips
    with zipfile.ZipFile(io.BytesIO(uploaded_zips[zip_key]), "r") as zf:
        assert sorted(zf.namelist()) == ["IMG_001 (2).jpg", "IMG_001.jpg"]
        assert zf.read("IMG_001.jpg") == b"ORIG_A"
        assert zf.read("IMG_001 (2).jpg") == b"ORIG_B"

    with worker_db() as db:
        job = db.get(ExportJob, "exp1")
        assert job.status == "completed"
        assert job.photo_count == 2
        assert job.object_key == zip_key


def test_ensure_model_file_downloads_from_r2_when_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.ml import model_loader

    downloaded: list[tuple[str, str]] = []

    def fake_download(key: str, dest_path: str) -> None:
        downloaded.append((key, dest_path))
        Path(dest_path).write_bytes(b"onnx-bytes")

    monkeypatch.setattr(model_loader.r2, "download_file", fake_download)

    missing_path = tmp_path / "expression_classifier.onnx"
    resolved = ensure_model_file(missing_path, r2_prefix="models")
    assert resolved == missing_path
    assert missing_path.read_bytes() == b"onnx-bytes"
    assert len(downloaded) == 1
    assert downloaded[0][0] == "models/expression_classifier.onnx"

    # Second call uses cached local file without hitting R2 again
    assert ensure_model_file(missing_path, r2_prefix="models") == missing_path
    assert len(downloaded) == 1


def test_export_zip_permanent_missing_r2_records_error_message(
    worker_db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from botocore.exceptions import ClientError

    def missing_download(key: str) -> bytes:
        raise ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "Not Found"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
            "GetObject",
        )

    monkeypatch.setattr(export_zip.r2, "download_bytes", missing_download)

    with worker_db() as db:
        db.add_all(
            [
                Photo(
                    id="missing1",
                    project_id="proj_err",
                    object_key="originals/proj_err/missing1.jpg",
                    filename="missing_photo.jpg",
                    mime_type="image/jpeg",
                    file_size=100,
                    curation_status="keep",
                    processing_status="completed",
                ),
                ExportJob(id="exp_err", project_id="proj_err", status="queued"),
            ]
        )
        db.commit()

    res = export_zip.create_export_zip.run("exp_err")
    assert res["status"] == "failed"
    assert "missing_photo.jpg" in str(res["error"])

    with worker_db() as db:
        job = db.get(ExportJob, "exp_err")
        assert job is not None
        assert job.status == "failed"
        assert job.error_message is not None
        assert "missing_photo.jpg" in job.error_message
        assert job.completed_at is not None

    # Already-failed job must be skipped instead of revived
    skipped = export_zip.run_create_export_zip("exp_err")
    assert skipped["status"] == "failed"
    assert skipped["skipped"] is True
