from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from apps.api.app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from apps.api.app.repositories import user_repository
from apps.api.app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)


def register_user(db: Session, payload: RegisterRequest) -> AuthTokenResponse:
    existing = user_repository.get_user_by_email(db, payload.email)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = user_repository.create_user(
        db,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    token = create_access_token(user.id)
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


def authenticate_user(db: Session, payload: LoginRequest) -> AuthTokenResponse:
    user = user_repository.get_user_by_email(db, payload.email)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user.id)
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )
