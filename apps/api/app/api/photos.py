from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from apps.api.app.core.database import get_db
from apps.api.app.core.rate_limit import rate_limit_by_user
from apps.api.app.core.security import get_current_user
from apps.api.app.models.user import User
from apps.api.app.schemas.photo import (
    CurationStatus,
    CurationUpdateRequest,
    CurationUpdateResponse,
    PhotoDetailResponse,
    PhotoListResponse,
    PhotoProcessingStatusResponse,
    ProcessingStatus,
    ReprocessResponse,
)
from apps.api.app.services import photo_service

router = APIRouter(tags=["photos"])


@router.get("/photos", response_model=PhotoListResponse)
def list_all_photos(
    project_id: str | None = Query(default=None),
    expression: str | None = Query(default=None),
    curation_status: CurationStatus | None = Query(default=None),
    processing_status: ProcessingStatus | None = Query(default=None),
    has_faces: bool | None = Query(default=None),
    has_face: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PhotoListResponse:
    return photo_service.list_photos(
        db,
        user_id=current_user.id,
        project_id=project_id,
        expression=expression,
        curation_status=curation_status,
        processing_status=processing_status,
        has_faces=has_faces if has_faces is not None else has_face,
        page=page,
        page_size=page_size,
    )


@router.get("/projects/{project_id}/photos", response_model=PhotoListResponse)
def list_project_photos(
    project_id: str,
    expression: str | None = Query(default=None),
    curation_status: CurationStatus | None = Query(default=None),
    processing_status: ProcessingStatus | None = Query(default=None),
    has_faces: bool | None = Query(default=None),
    has_face: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PhotoListResponse:
    return photo_service.list_photos(
        db,
        user_id=current_user.id,
        project_id=project_id,
        expression=expression,
        curation_status=curation_status,
        processing_status=processing_status,
        has_faces=has_faces if has_faces is not None else has_face,
        page=page,
        page_size=page_size,
    )


@router.get("/photos/{photo_id}", response_model=PhotoDetailResponse)
def get_photo_detail(
    photo_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PhotoDetailResponse:
    return photo_service.get_photo_detail(db, photo_id, current_user.id)


@router.get("/photos/{photo_id}/processing", response_model=PhotoProcessingStatusResponse)
def get_photo_processing_status(
    photo_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PhotoProcessingStatusResponse:
    return photo_service.get_photo_processing_status(db, photo_id, current_user.id)


@router.patch("/photos/{photo_id}/curation", response_model=CurationUpdateResponse)
def update_photo_curation(
    photo_id: str,
    payload: CurationUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CurationUpdateResponse:
    return photo_service.update_curation_status(db, photo_id, current_user.id, payload)


@router.post(
    "/photos/{photo_id}/reprocess",
    response_model=ReprocessResponse,
    dependencies=[Depends(rate_limit_by_user("photo_reprocess", limit=15, window_seconds=60))],
)
def reprocess_photo(
    photo_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReprocessResponse:
    return photo_service.reprocess_photo(db, photo_id, current_user.id)
