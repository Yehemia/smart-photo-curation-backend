from __future__ import annotations

from collections.abc import Generator

import pytest

from apps.api.app.core import rate_limit


@pytest.fixture(autouse=True)
def _isolate_rate_limiter(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    rate_limit.reset_rate_limiter()
    monkeypatch.setattr(rate_limit, "_get_redis_client", lambda: None)
    try:
        yield
    finally:
        rate_limit.reset_rate_limiter()
