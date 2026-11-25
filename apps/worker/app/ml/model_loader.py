from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import onnxruntime as ort

from app.core.config import settings
from app.integrations import r2

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelBundle:
    detector_session: ort.InferenceSession
    detector_config: dict[str, Any]
    detector_version: str
    classifier_session: ort.InferenceSession
    classifier_config: dict[str, Any]
    classifier_version: str
    id_to_label: dict[int, str]


def _read_json(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _build_version(config: dict[str, Any], default_key: str) -> str:
    key = str(config.get("model_key") or default_key).strip()
    version = str(config.get("model_version") or "1.0.0").strip()
    return version if version.startswith(key) else f"{key}-v{version}"


def ensure_model_file(local_path: Path, r2_prefix: str | None = None) -> Path:
    if local_path.is_file() and local_path.stat().st_size > 0:
        return local_path

    prefix = (r2_prefix if r2_prefix is not None else settings.models_r2_prefix).strip("/")
    r2_key = f"{prefix}/{local_path.name}" if prefix else local_path.name

    target_dir = local_path.parent
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        probe = target_dir / f".write_test_{os.getpid()}"
        probe.touch()
        probe.unlink()
        dest_path = local_path
    except OSError:
        fallback_dir = Path(tempfile.gettempdir()) / "spca-models"
        fallback_dir.mkdir(parents=True, exist_ok=True)
        dest_path = fallback_dir / local_path.name
        if dest_path.is_file() and dest_path.stat().st_size > 0:
            return dest_path

    tmp_path = dest_path.with_name(f".{dest_path.name}.tmp.{os.getpid()}")
    logger.info("Downloading missing ONNX model from R2 key=%s to %s", r2_key, dest_path)
    try:
        r2.download_file(r2_key, str(tmp_path))
        os.replace(tmp_path, dest_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return dest_path


def load_model_bundle(models_dir: Path | None = None) -> ModelBundle:
    base_dir = models_dir or settings.models_dir

    fd_config = _read_json(base_dir / "face_detector_config.json")
    ec_config = _read_json(base_dir / "expression_classifier_config.json")
    labels_raw = _read_json(base_dir / "labels.json")

    id_to_label_raw = labels_raw.get("id_to_label")
    if isinstance(id_to_label_raw, dict):
        id_to_label = {int(idx): str(label).strip().title() for idx, label in id_to_label_raw.items()}
    else:
        classes = labels_raw.get("classes", [])
        id_to_label = {idx: str(label).strip().title() for idx, label in enumerate(classes)}

    fd_path = ensure_model_file(base_dir / str(fd_config.get("artifact_file") or "face_detector.onnx"))
    ec_path = ensure_model_file(
        base_dir / str(ec_config.get("artifact_file") or "expression_classifier.onnx")
    )

    sess_options = ort.SessionOptions()
    sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

    fd_session = ort.InferenceSession(
        str(fd_path),
        sess_options=sess_options,
        providers=["CPUExecutionProvider"],
    )
    ec_session = ort.InferenceSession(
        str(ec_path),
        sess_options=sess_options,
        providers=["CPUExecutionProvider"],
    )

    return ModelBundle(
        detector_session=fd_session,
        detector_config=fd_config,
        detector_version=_build_version(fd_config, "face-detector"),
        classifier_session=ec_session,
        classifier_config=ec_config,
        classifier_version=_build_version(ec_config, "expression-classifier"),
        id_to_label=id_to_label,
    )


@lru_cache(maxsize=1)
def get_model_bundle() -> ModelBundle:
    return load_model_bundle()
