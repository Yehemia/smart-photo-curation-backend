from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.ml.model_loader import ModelBundle

_SCRFD_STRIDES = (8, 16, 32)
_NUM_ANCHORS = 2


@dataclass(frozen=True)
class DetectedFace:
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    detection_confidence: float
    detector_version: str


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> list[int]:
    if len(boxes) == 0:
        return []

    x1 = boxes[:, 0]
    y1 = boxes[:, 1]
    x2 = boxes[:, 2]
    y2 = boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]

    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break

        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])

        inter_w = np.maximum(0.0, xx2 - xx1)
        inter_h = np.maximum(0.0, yy2 - yy1)
        inter = inter_w * inter_h
        union = areas[i] + areas[order[1:]] - inter
        iou = np.where(union > 0.0, inter / union, 0.0)

        remaining = np.where(iou <= iou_threshold)[0]
        order = order[remaining + 1]

    return keep


def _build_anchor_centers(feat_h: int, feat_w: int, stride: int) -> np.ndarray:
    grid_y, grid_x = np.mgrid[:feat_h, :feat_w]
    centers = np.stack([grid_x, grid_y], axis=-1).astype(np.float32)
    centers = (centers * stride).reshape((-1, 2))
    return np.stack([centers] * _NUM_ANCHORS, axis=1).reshape((-1, 2))


def detect_faces(image_bgr: np.ndarray, bundle: ModelBundle) -> list[DetectedFace]:
    orig_h, orig_w = image_bgr.shape[:2]
    if orig_h <= 0 or orig_w <= 0:
        return []

    input_spec = bundle.detector_config.get("input_spec", {})
    rec_size = input_spec.get("recommended_size", [640, 640])
    input_w, input_h = int(rec_size[0]), int(rec_size[1])
    input_name = str(input_spec.get("input_name") or bundle.detector_session.get_inputs()[0].name)

    output_contract = bundle.detector_config.get("output_contract", {})
    conf_threshold = float(output_contract.get("confidence_threshold", 0.25))
    nms_threshold = float(output_contract.get("iou_nms_threshold", 0.5))
    output_names = output_contract.get("output_names") or [
        o.name for o in bundle.detector_session.get_outputs()
    ]

    im_ratio = orig_h / orig_w
    model_ratio = input_h / input_w
    if im_ratio > model_ratio:
        new_height = input_h
        new_width = max(1, int(new_height / im_ratio))
    else:
        new_width = input_w
        new_height = max(1, int(new_width * im_ratio))

    det_scale = float(new_height) / float(orig_h)
    resized = cv2.resize(image_bgr, (new_width, new_height))
    canvas = np.zeros((input_h, input_w, 3), dtype=np.uint8)
    canvas[:new_height, :new_width, :] = resized

    blob = cv2.dnn.blobFromImage(
        canvas,
        1.0 / 128.0,
        (input_w, input_h),
        (127.5, 127.5, 127.5),
        swapRB=True,
    )
    outputs = bundle.detector_session.run(list(output_names), {input_name: blob})

    fmc = len(_SCRFD_STRIDES)
    all_boxes: list[np.ndarray] = []
    all_scores: list[np.ndarray] = []

    for idx, stride in enumerate(_SCRFD_STRIDES):
        scores = np.asarray(outputs[idx], dtype=np.float32).reshape(-1)
        bbox_preds = np.asarray(outputs[idx + fmc], dtype=np.float32).reshape(-1, 4) * float(stride)

        feat_h = input_h // stride
        feat_w = input_w // stride
        centers = _build_anchor_centers(feat_h, feat_w, stride)

        pos_idx = np.where(scores >= conf_threshold)[0]
        if pos_idx.size == 0:
            continue

        sel_centers = centers[pos_idx]
        sel_deltas = bbox_preds[pos_idx]
        x1 = (sel_centers[:, 0] - sel_deltas[:, 0]) / det_scale
        y1 = (sel_centers[:, 1] - sel_deltas[:, 1]) / det_scale
        x2 = (sel_centers[:, 0] + sel_deltas[:, 2]) / det_scale
        y2 = (sel_centers[:, 1] + sel_deltas[:, 3]) / det_scale

        all_boxes.append(np.stack([x1, y1, x2, y2], axis=-1))
        all_scores.append(scores[pos_idx])

    if not all_boxes:
        return []

    boxes = np.concatenate(all_boxes, axis=0)
    scores = np.concatenate(all_scores, axis=0)
    keep_indices = _nms(boxes, scores, nms_threshold)

    results: list[DetectedFace] = []
    for idx in keep_indices:
        x1, y1, x2, y2 = boxes[idx]
        cx1 = max(0.0, min(float(x1), float(orig_w)))
        cy1 = max(0.0, min(float(y1), float(orig_h)))
        cx2 = max(0.0, min(float(x2), float(orig_w)))
        cy2 = max(0.0, min(float(y2), float(orig_h)))

        bw = cx2 - cx1
        bh = cy2 - cy1
        if bw < 2.0 or bh < 2.0:
            continue

        results.append(
            DetectedFace(
                bbox_x=cx1 / float(orig_w),
                bbox_y=cy1 / float(orig_h),
                bbox_width=bw / float(orig_w),
                bbox_height=bh / float(orig_h),
                detection_confidence=float(scores[idx]),
                detector_version=bundle.detector_version,
            )
        )

    return results
