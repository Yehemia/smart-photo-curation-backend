from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from apps.api.app.core.database import get_db
from apps.api.app.core.rate_limit import rate_limit_by_user
from apps.api.app.core.security import get_current_user
from apps.api.app.models.user import User
from apps.api.app.schemas.upload import (
    BatchUploadUrlsRequest,
    BatchUploadUrlsResponse,
    ConfirmUploadsRequest,
    ConfirmUploadsResponse,
)
from apps.api.app.services import upload_service

router = APIRouter(prefix="/projects/{project_id}/photos", tags=["uploads"])


@router.post(
    "/upload-urls",
    response_model=BatchUploadUrlsResponse,
    dependencies=[Depends(rate_limit_by_user("upload_urls", limit=30, window_seconds=60))],
)
def request_upload_urls(
    project_id: str,
    payload: BatchUploadUrlsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BatchUploadUrlsResponse:
    return upload_service.create_batch_upload_urls(db, project_id, current_user.id, payload)


@router.post(
    "/confirm-uploads",
    response_model=ConfirmUploadsResponse,
    dependencies=[Depends(rate_limit_by_user("confirm_uploads", limit=20, window_seconds=60))],
)
def confirm_uploads(
    project_id: str,
    payload: ConfirmUploadsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConfirmUploadsResponse:
    return upload_service.confirm_batch_uploads(db, project_id, current_user.id, payload)
