from __future__ import annotations

import ssl
import time
from collections.abc import Generator
from typing import Any

import certifi
from pymysql.err import OperationalError as PyMySQLOperationalError
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from apps.api.app.core.config import settings

_TRANSIENT_MYSQL_CODES = {2003, 2006, 2013}


class Base(DeclarativeBase):
    pass


def build_connect_args(url: str) -> dict[str, object]:
    args: dict[str, object] = {}
    if url.startswith("mysql"):
        args["connect_timeout"] = 15
    if "tidbcloud.com" in url:
        args["ssl"] = ssl.create_default_context(cafile=certifi.where())
    return args


def _connect_with_retry(
    connect_fn: Any,
    cargs: tuple[Any, ...],
    cparams: dict[str, Any],
    *,
    max_attempts: int = 3,
    backoff_seconds: float = 0.5,
) -> Any:
    for attempt in range(1, max_attempts + 1):
        try:
            return connect_fn(*cargs, **cparams)
        except PyMySQLOperationalError as exc:
            code = exc.args[0] if exc.args else None
            if code not in _TRANSIENT_MYSQL_CODES or attempt >= max_attempts:
                raise
            time.sleep(backoff_seconds * attempt)


def create_db_engine(url: str | None = None) -> Engine:
    db_url = url or settings.sqlalchemy_database_url
    kwargs: dict[str, object] = {
        "connect_args": build_connect_args(db_url),
        "pool_pre_ping": True,
    }
    if not db_url.startswith("sqlite"):
        kwargs["pool_recycle"] = 300

    db_engine = create_engine(db_url, **kwargs)
    if db_url.startswith("mysql"):

        @event.listens_for(db_engine, "do_connect")
        def _do_connect(dialect: Any, _conn_rec: Any, cargs: Any, cparams: Any) -> Any:
            return _connect_with_retry(dialect.connect, tuple(cargs), dict(cparams))

    return db_engine


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
