from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from apps.api.app.core.database import get_db
from apps.api.app.core.rate_limit import rate_limit_by_user
from apps.api.app.core.security import get_current_user
from apps.api.app.models.user import User
from apps.api.app.schemas.export import ExportDownloadResponse, ExportJobResponse
from apps.api.app.services import export_service

router = APIRouter(tags=["exports"])


@router.get("/exports", response_model=list[ExportJobResponse])
def list_exports(
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ExportJobResponse]:
    return export_service.list_exports(db, user_id=current_user.id, project_id=project_id)


@router.post(
    "/projects/{project_id}/exports",
    response_model=ExportJobResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_user("export_create", limit=5, window_seconds=60))],
)
def create_export(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExportJobResponse:
    return export_service.create_export(db, project_id, current_user.id)


@router.get("/exports/{export_id}", response_model=ExportJobResponse)
def get_export(
    export_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExportJobResponse:
    return export_service.get_export(db, export_id, current_user.id)


@router.get(
    "/exports/{export_id}/download",
    response_model=ExportDownloadResponse,
    dependencies=[Depends(rate_limit_by_user("export_download", limit=30, window_seconds=60))],
)
def download_export(
    export_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExportDownloadResponse:
    return export_service.get_export_download(db, export_id, current_user.id)
