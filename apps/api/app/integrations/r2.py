from __future__ import annotations

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from apps.api.app.core.config import settings


def is_r2_configured() -> bool:
    values = (
        settings.r2_account_id.strip(),
        settings.r2_access_key_id.strip(),
        settings.r2_secret_access_key.strip(),
        settings.r2_bucket_name.strip(),
    )
    if any(not v for v in values):
        return False
    return not any("your-" in v for v in values)


@lru_cache(maxsize=1)
def get_r2_client() -> Any:
    endpoint_url = f"https://{settings.r2_account_id.strip()}.r2.cloudflarestorage.com"
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.r2_access_key_id.strip(),
        aws_secret_access_key=settings.r2_secret_access_key.strip(),
        region_name="auto",
        config=Config(signature_version="s3v4"),
    )


def delete_objects(keys: list[str]) -> None:
    clean_keys = [k for k in dict.fromkeys(keys) if k]
    if not clean_keys or not is_r2_configured():
        return

    client = get_r2_client()
    bucket = settings.r2_bucket_name.strip()
    for start in range(0, len(clean_keys), 1000):
        batch = [{"Key": key} for key in clean_keys[start : start + 1000]]
        client.delete_objects(Bucket=bucket, Delete={"Objects": batch, "Quiet": True})
