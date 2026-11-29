from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "mysql+pymysql://user:password@localhost:4000/smart_photo_curation"
    redis_url: str = "redis://localhost:6379/0"

    # Cloudflare R2
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = "smart-photo-curation"

    # Worker & ML settings
    models_dir: Path = _DEFAULT_MODELS_DIR
    models_r2_prefix: str = "models"
    thumbnail_max_size: int = 512
    thumbnail_quality: int = 80
    max_task_retries: int = 3
    export_task_soft_time_limit: int = 240
    export_task_time_limit: int = 300

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("mysql://"):
            return "mysql+pymysql://" + url[len("mysql://") :]
        return url


settings = WorkerSettings()
