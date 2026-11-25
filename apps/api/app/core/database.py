from __future__ import annotations

import ssl
from collections.abc import Generator

import certifi
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from apps.api.app.core.config import settings


class Base(DeclarativeBase):
    pass


def build_connect_args(url: str) -> dict[str, object]:
    if "tidbcloud.com" in url:
        return {"ssl": ssl.create_default_context(cafile=certifi.where())}
    return {}


def create_db_engine(url: str | None = None) -> Engine:
    db_url = url or settings.sqlalchemy_database_url
    kwargs: dict[str, object] = {
        "connect_args": build_connect_args(db_url),
        "pool_pre_ping": True,
    }
    if not db_url.startswith("sqlite"):
        kwargs["pool_recycle"] = 300
    return create_engine(db_url, **kwargs)


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
