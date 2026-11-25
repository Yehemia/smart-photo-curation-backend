from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

EXPRESSION_LABELS = (
    "Angry",
    "Disgust",
    "Fear",
    "Happy",
    "Sad",
    "Surprise",
    "Neutral",
)

_EXPRESSION_CANONICAL = {label.lower(): label for label in EXPRESSION_LABELS}

CurationStatus = Literal["pending", "keep", "reject"]
ProcessingStatus = Literal["uploading", "queued", "processing", "completed", "failed"]


def normalize_expression_label(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    canonical = _EXPRESSION_CANONICAL.get(cleaned)
    if canonical is None:
        raise ValueError(f"Unsupported expression label: {value}")
    return canonical


class PredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    predicted_label: str
    confidence: float
    probabilities: dict[str, float] | dict[str, Any] | None
    classifier_version: str
    created_at: datetime


class FaceSummaryResponse(BaseModel):
    id: str
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    detection_confidence: float
    detector_version: str
    prediction: PredictionResponse | None = None


class PhotoListItem(BaseModel):
    id: str
    project_id: str
    filename: str
    mime_type: str
    file_size: int
    width: int | None
    height: int | None
    processing_status: str
    curation_status: str
    created_at: datetime
    thumbnail_url: str | None
    face_count: int
    top_expression: str | None
    top_confidence: float | None
    expressions: list[str]
    faces: list[FaceSummaryResponse]


class PhotoListResponse(BaseModel):
    items: list[PhotoListItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool = False


class ProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    photo_id: str
    task_id: str | None
    status: str
    attempts: int
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class PhotoDetailResponse(BaseModel):
    id: str
    project_id: str
    filename: str
    mime_type: str
    file_size: int
    width: int | None
    height: int | None
    processing_status: str
    curation_status: str
    created_at: datetime
    original_url: str | None
    thumbnail_url: str | None
    face_count: int
    faces: list[FaceSummaryResponse]
    latest_job: ProcessingJobResponse | None


class PhotoProcessingStatusResponse(BaseModel):
    photo_id: str
    processing_status: str
    latest_job: ProcessingJobResponse | None
    jobs: list[ProcessingJobResponse]


class CurationUpdateRequest(BaseModel):
    curation_status: CurationStatus

    @field_validator("curation_status", mode="before")
    @classmethod
    def normalize_status(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


class CurationUpdateResponse(BaseModel):
    photo_id: str
    curation_status: CurationStatus


class ReprocessResponse(BaseModel):
    photo_id: str
    job_id: str
    task_id: str
    processing_status: str
