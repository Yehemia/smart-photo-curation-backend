"""Phase 0 PoC connectivity verifier for TiDB Cloud, Cloudflare R2, and Redis.

Run from repository root:
    uv run python scripts/check_connections.py
"""

from __future__ import annotations

import ssl
import sys
import uuid
from dataclasses import dataclass
from typing import Callable

import boto3
import certifi
import httpx
import redis
from botocore.config import Config
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text


class ConnectionSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    redis_url: str = ""
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    jwt_secret_key: str = ""


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def _is_placeholder(value: str) -> bool:
    v = value.strip()
    if not v:
        return True
    markers = ("your-", "change-me", "user:password", "<", ">")
    return any(marker in v for marker in markers)


def normalize_database_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("mysql://"):
        return "mysql+pymysql://" + cleaned[len("mysql://"):]
    return cleaned


def check_database(settings: ConnectionSettings) -> CheckResult:
    raw_url = settings.database_url.strip()
    if _is_placeholder(raw_url):
        return CheckResult(
            "Database (TiDB)",
            False,
            "DATABASE_URL belum diisi atau masih placeholder di .env",
        )

    if raw_url.startswith(("postgres://", "postgresql://", "postgresql+")):
        return CheckResult(
            "Database (TiDB)",
            False,
            "DATABASE_URL memakai protokol PostgreSQL. Proyek ini menggunakan TiDB Cloud MySQL-compatible (mysql+pymysql://...).",
        )

    url = normalize_database_url(raw_url)
    connect_args: dict[str, object] = {}
    if "tidbcloud.com" in url:
        connect_args["ssl"] = ssl.create_default_context(cafile=certifi.where())

    engine = None
    try:
        engine = create_engine(
            url,
            connect_args=connect_args,
            pool_pre_ping=True,
            pool_recycle=300,
        )
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            version = conn.execute(text("SELECT version()")).scalar_one_or_none()
        return CheckResult("Database (TiDB)", True, f"Connected ({version})")
    except Exception as exc:  # noqa: BLE001
        return CheckResult("Database (TiDB)", False, f"{type(exc).__name__}: {exc}")
    finally:
        if engine is not None:
            engine.dispose()


def check_r2(settings: ConnectionSettings) -> CheckResult:
    required = {
        "R2_ACCOUNT_ID": settings.r2_account_id,
        "R2_ACCESS_KEY_ID": settings.r2_access_key_id,
        "R2_SECRET_ACCESS_KEY": settings.r2_secret_access_key,
        "R2_BUCKET_NAME": settings.r2_bucket_name,
    }
    missing = [k for k, v in required.items() if _is_placeholder(v)]
    if missing:
        return CheckResult(
            "Cloudflare R2",
            False,
            f"Variabel belum diisi/placeholder: {', '.join(missing)}",
        )

    endpoint_url = f"https://{settings.r2_account_id.strip()}.r2.cloudflarestorage.com"
    bucket = settings.r2_bucket_name.strip()
    test_key = f"_poc_checks/{uuid.uuid4().hex}.txt"
    payload = b"spca-r2-poc-ok"

    client = boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.r2_access_key_id.strip(),
        aws_secret_access_key=settings.r2_secret_access_key.strip(),
        region_name="auto",
        config=Config(signature_version="s3v4"),
    )

    uploaded = False
    try:
        put_url = client.generate_presigned_url(
            "put_object",
            Params={"Bucket": bucket, "Key": test_key, "ContentType": "text/plain"},
            ExpiresIn=120,
        )
        put_resp = httpx.put(
            put_url,
            content=payload,
            headers={"Content-Type": "text/plain"},
            timeout=15.0,
        )
        put_resp.raise_for_status()
        uploaded = True

        head = client.head_object(Bucket=bucket, Key=test_key)
        if head.get("ContentLength") != len(payload):
            return CheckResult("Cloudflare R2", False, "HEAD ContentLength mismatch")

        get_url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": test_key},
            ExpiresIn=120,
        )
        get_resp = httpx.get(get_url, timeout=15.0)
        get_resp.raise_for_status()
        if get_resp.content != payload:
            return CheckResult("Cloudflare R2", False, "Presigned GET content mismatch")

        return CheckResult("Cloudflare R2", True, f"PUT + HEAD + GET + DELETE ok (bucket: {bucket})")
    except Exception as exc:  # noqa: BLE001
        return CheckResult("Cloudflare R2", False, f"{type(exc).__name__}: {exc}")
    finally:
        if uploaded:
            try:
                client.delete_object(Bucket=bucket, Key=test_key)
            except Exception:  # noqa: BLE001
                pass


def check_redis(settings: ConnectionSettings) -> CheckResult:
    url = settings.redis_url.strip()
    if _is_placeholder(url):
        return CheckResult("Redis", False, "REDIS_URL belum diisi di .env")

    if url.startswith(("http://", "https://")):
        return CheckResult(
            "Redis",
            False,
            "REDIS_URL memakai HTTP/REST URL. Celery butuh Redis TCP/TLS URL (redis:// atau rediss://).",
        )

    client = None
    try:
        client = redis.from_url(url, socket_connect_timeout=5, socket_timeout=5)
        pong = client.ping()
        mode = "Upstash/TLS" if url.startswith("rediss://") else "Local/TCP"
        return CheckResult("Redis", bool(pong), f"PING -> PONG ({mode})")
    except Exception as exc:  # noqa: BLE001
        hint = ""
        if "localhost" in url or "127.0.0.1" in url:
            hint = " | Hint: nyalakan Docker Desktop lalu jalankan: docker compose -f docker/docker-compose.yml up -d redis"
        return CheckResult("Redis", False, f"{type(exc).__name__}: {exc}{hint}")
    finally:
        if client is not None:
            client.close()


def check_jwt_secret(settings: ConnectionSettings) -> CheckResult:
    secret = settings.jwt_secret_key.strip()
    if _is_placeholder(secret):
        return CheckResult("JWT Secret", False, "JWT_SECRET_KEY belum diisi atau masih placeholder")
    if len(secret) < 16:
        return CheckResult("JWT Secret", False, "JWT_SECRET_KEY terlalu pendek (minimal 16 karakter)")
    return CheckResult("JWT Secret", True, f"Configured ({len(secret)} chars)")


def run_checks(settings: ConnectionSettings) -> list[CheckResult]:
    checks: list[Callable[[ConnectionSettings], CheckResult]] = [
        check_database,
        check_r2,
        check_redis,
        check_jwt_secret,
    ]
    return [fn(settings) for fn in checks]


def main() -> int:
    settings = ConnectionSettings()
    results = run_checks(settings)

    all_ok = True
    for res in results:
        status = "OK  " if res.ok else "FAIL"
        print(f"[{status}] {res.name}: {res.detail}")
        if not res.ok:
            all_ok = False

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
