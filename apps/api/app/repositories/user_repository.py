from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.app.models.user import User


def get_user_by_email(db: Session, email: str) -> User | None:
    normalized = email.strip().lower()
    stmt = select(User).where(User.email == normalized)
    return db.scalar(stmt)


def create_user(db: Session, email: str, password_hash: str) -> User:
    user = User(email=email.strip().lower(), password_hash=password_hash)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
