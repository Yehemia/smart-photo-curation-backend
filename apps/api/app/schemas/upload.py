from __future__ import annotations

from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ALLOWED_MIME_EXTENSIONS: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


class UploadFileSpec(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]
    file_size: int = Field(gt=0)

    @field_validator("filename")
    @classmethod
    def sanitize_filename(cls, value: str) -> str:
        name = PurePosixPath(value.replace("\\", "/")).name.strip()
        if not name:
            raise ValueError("Filename cannot be empty")
        return name[:255]


class BatchUploadUrlsRequest(BaseModel):
    files: list[UploadFileSpec] = Field(min_length=1, max_length=200)


class PresignedUploadItem(BaseModel):
    photo_id: str
    filename: str
    object_key: str
    mime_type: str
    upload_url: str
    expires_in: int


class BatchUploadUrlsResponse(BaseModel):
    items: list[PresignedUploadItem]


class ConfirmUploadsRequest(BaseModel):
    photo_ids: list[str] = Field(min_length=1, max_length=200)


class ConfirmedPhotoItem(BaseModel):
    photo_id: str
    job_id: str | None
    task_id: str | None
    processing_status: str


class ConfirmUploadsResponse(BaseModel):
    confirmed: list[ConfirmedPhotoItem]
