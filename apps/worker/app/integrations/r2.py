from __future__ import annotations

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from app.core.config import settings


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


def download_bytes(key: str) -> bytes:
    client = get_r2_client()
    response = client.get_object(Bucket=settings.r2_bucket_name.strip(), Key=key)
    return bytes(response["Body"].read())


def download_file(key: str, dest_path: str) -> None:
    client = get_r2_client()
    client.download_file(
        Bucket=settings.r2_bucket_name.strip(),
        Key=key,
        Filename=dest_path,
    )


def upload_bytes(key: str, data: bytes, content_type: str) -> None:
    client = get_r2_client()
    client.put_object(
        Bucket=settings.r2_bucket_name.strip(),
        Key=key,
        Body=data,
        ContentType=content_type,
    )


def upload_file(key: str, file_path: str, content_type: str) -> None:
    client = get_r2_client()
    client.upload_file(
        Filename=file_path,
        Bucket=settings.r2_bucket_name.strip(),
        Key=key,
        ExtraArgs={"ContentType": content_type},
    )
