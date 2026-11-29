from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from apps.api.app.core.database import get_db
from apps.api.app.core.rate_limit import rate_limit_by_ip
from apps.api.app.core.security import get_current_user
from apps.api.app.models.user import User
from apps.api.app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from apps.api.app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_ip("auth_register", limit=10, window_seconds=60))],
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    return auth_service.register_user(db, payload)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_by_ip("auth_login", limit=20, window_seconds=60))],
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    return auth_service.authenticate_user(db, payload)


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
