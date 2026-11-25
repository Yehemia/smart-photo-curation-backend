from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.ml.detector import DetectedFace
from app.ml.model_loader import ModelBundle


@dataclass(frozen=True)
class ExpressionResult:
    predicted_label: str
    confidence: float
    probabilities: dict[str, float]
    classifier_version: str


def _preprocess_face_crop(
    image_bgr: np.ndarray,
    face: DetectedFace,
    *,
    target_size: tuple[int, int],
    scale: float,
    square_center_crop: bool,
) -> np.ndarray:
    img_h, img_w = image_bgr.shape[:2]
    x1 = max(0, min(int(round(face.bbox_x * img_w)), img_w - 1))
    y1 = max(0, min(int(round(face.bbox_y * img_h)), img_h - 1))
    x2 = max(x1 + 1, min(int(round((face.bbox_x + face.bbox_width) * img_w)), img_w))
    y2 = max(y1 + 1, min(int(round((face.bbox_y + face.bbox_height) * img_h)), img_h))

    crop = image_bgr[y1:y2, x1:x2]
    crop_h, crop_w = crop.shape[:2]

    if square_center_crop and crop_h != crop_w:
        side = min(crop_h, crop_w)
        top = (crop_h - side) // 2
        left = (crop_w - side) // 2
        crop = crop[top : top + side, left : left + side]

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    interp = cv2.INTER_AREA if min(crop.shape[:2]) >= target_size[0] else cv2.INTER_LINEAR
    resized = cv2.resize(gray, target_size, interpolation=interp)
    normalized = resized.astype(np.float32) * np.float32(scale)
    return normalized[np.newaxis, :, :]


def classify_faces(
    image_bgr: np.ndarray,
    faces: list[DetectedFace],
    bundle: ModelBundle,
) -> list[ExpressionResult]:
    if not faces:
        return []

    prep = bundle.classifier_config.get("preprocessing", {})
    resize_cfg = prep.get("resize", [48, 48])
    target_size = (int(resize_cfg[0]), int(resize_cfg[1]))
    scale = float(prep.get("normalization", {}).get("scale", 1.0 / 255.0))
    square_center_crop = bool(prep.get("square_center_crop_if_non_square", True))

    batch = np.stack(
        [
            _preprocess_face_crop(
                image_bgr,
                face,
                target_size=target_size,
                scale=scale,
                square_center_crop=square_center_crop,
            )
            for face in faces
        ],
        axis=0,
    ).astype(np.float32)

    input_name = bundle.classifier_session.get_inputs()[0].name
    output_name = bundle.classifier_session.get_outputs()[0].name
    probs_batch = bundle.classifier_session.run([output_name], {input_name: batch})[0]

    results: list[ExpressionResult] = []
    for row in probs_batch:
        probs_arr = np.asarray(row, dtype=np.float32)
        total = float(probs_arr.sum())
        if total > 0.0 and abs(total - 1.0) > 1e-3:
            probs_arr = probs_arr / total

        best_idx = int(np.argmax(probs_arr))
        probabilities = {
            bundle.id_to_label.get(idx, str(idx)): float(probs_arr[idx])
            for idx in range(len(probs_arr))
        }
        results.append(
            ExpressionResult(
                predicted_label=bundle.id_to_label.get(best_idx, str(best_idx)),
                confidence=float(probs_arr[best_idx]),
                probabilities=probabilities,
                classifier_version=bundle.classifier_version,
            )
        )

    return results
