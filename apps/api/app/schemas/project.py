from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)


class ProjectStats(BaseModel):
    total_photos: int = 0
    uploading: int = 0
    queued: int = 0
    processing: int = 0
    completed: int = 0
    failed: int = 0
    pending: int = 0
    keep: int = 0
    reject: int = 0


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    description: str | None
    created_at: datetime
    stats: ProjectStats


class ProjectDetailResponse(ProjectResponse):
    expression_counts: dict[str, int]
