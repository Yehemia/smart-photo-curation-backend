from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import certifi
import redis
from fastapi import Depends, HTTPException, Request, status

from apps.api.app.core.config import settings
from apps.api.app.core.security import get_current_user
from apps.api.app.models.user import User

logger = logging.getLogger(__name__)

_REDIS_RETRY_COOLDOWN_SECONDS = 30.0

_redis_client: redis.Redis | None = None
_redis_url_cached: str | None = None
_redis_unavailable_until: float = 0.0
_lock = threading.Lock()
_memory_counts: dict[tuple[str, str, int], tuple[int, float]] = {}


def _get_redis_client() -> redis.Redis | None:
    global _redis_client, _redis_url_cached
    if time.monotonic() < _redis_unavailable_until:
        return None

    url = settings.redis_url.strip()
    if not url or not url.startswith(("redis://", "rediss://")):
        return None

    with _lock:
        if _redis_client is not None and _redis_url_cached == url:
            return _redis_client

        kwargs: dict[str, Any] = {
            "socket_connect_timeout": 0.5,
            "socket_timeout": 0.5,
            "decode_responses": True,
        }
        if url.startswith("rediss://"):
            kwargs["ssl_cert_reqs"] = "required"
            kwargs["ssl_ca_certs"] = certifi.where()

        _redis_client = redis.Redis.from_url(url, **kwargs)
        _redis_url_cached = url
        return _redis_client


def _increment_memory(scope: str, identifier: str, bucket: int, expires_at: float, now: float) -> int:
    # shortcut: in-memory fallback is per-process; only used when Redis is unreachable or in tests
    with _lock:
        if len(_memory_counts) > 1000:
            stale_keys = [k for k, (_, exp) in _memory_counts.items() if exp <= now]
            for k in stale_keys:
                _memory_counts.pop(k, None)
        key = (scope, identifier, bucket)
        current, _ = _memory_counts.get(key, (0, expires_at))
        count = current + 1
        _memory_counts[key] = (count, expires_at)
        return count


def _increment_counter(scope: str, identifier: str, bucket: int, window_seconds: int, now: float) -> int:
    global _redis_unavailable_until
    client = _get_redis_client()
    if client is not None:
        redis_key = f"rl:{scope}:{identifier}:{bucket}"
        try:
            pipe = client.pipeline()
            pipe.incr(redis_key)
            pipe.expire(redis_key, window_seconds + 1)
            count, _ = pipe.execute()
            return int(count)
        except Exception as exc:  # noqa: BLE001
            _redis_unavailable_until = time.monotonic() + _REDIS_RETRY_COOLDOWN_SECONDS
            logger.warning("Rate limiter falling back to in-memory store (Redis unavailable): %s", exc)

    expires_at = float((bucket + 1) * window_seconds)
    return _increment_memory(scope, identifier, bucket, expires_at, now)


def enforce_rate_limit(
    scope: str,
    identifier: str,
    *,
    limit: int,
    window_seconds: int = 60,
) -> None:
    if not settings.rate_limit_enabled:
        return

    now = time.time()
    bucket = int(now // window_seconds)
    count = _increment_counter(scope, identifier, bucket, window_seconds, now)
    if count > limit:
        retry_after = max(1, (bucket + 1) * window_seconds - int(now))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many requests. Please try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_ip = forwarded.split(",", 1)[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit_by_ip(scope: str, *, limit: int, window_seconds: int = 60) -> Callable[..., None]:
    def _dependency(request: Request) -> None:
        enforce_rate_limit(scope, get_client_ip(request), limit=limit, window_seconds=window_seconds)

    return _dependency


def rate_limit_by_user(scope: str, *, limit: int, window_seconds: int = 60) -> Callable[..., None]:
    def _dependency(current_user: User = Depends(get_current_user)) -> None:
        enforce_rate_limit(scope, current_user.id, limit=limit, window_seconds=window_seconds)

    return _dependency


def reset_rate_limiter() -> None:
    global _redis_client, _redis_url_cached, _redis_unavailable_until
    with _lock:
        _memory_counts.clear()
        _redis_client = None
        _redis_url_cached = None
        _redis_unavailable_until = 0.0
