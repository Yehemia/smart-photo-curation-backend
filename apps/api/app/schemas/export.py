from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ExportJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    project_name: str
    status: str
    photo_count: int | None = None
    object_key: str | None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None


class ExportDownloadResponse(BaseModel):
    export_id: str
    download_url: str
    expires_in: int
    expires_at: datetime
