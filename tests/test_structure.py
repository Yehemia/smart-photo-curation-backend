import importlib
import json
import sys
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_api_health_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "api"}


def test_worker_celery_registration() -> None:
    worker_root = str(REPO_ROOT / "apps" / "worker")
    sys.path.insert(0, worker_root)
    try:
        celery_mod = importlib.import_module("app.celery_app")
        health_mod = importlib.import_module("app.tasks.health")
        assert "worker.ping" in celery_mod.celery_app.tasks
        assert health_mod.ping() == {"status": "pong"}
    finally:
        sys.path.remove(worker_root)


def test_vercel_and_pyproject_config() -> None:
    vercel_cfg = json.loads((REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))
    daemon = vercel_cfg["daemons"]["celery-worker"]
    worker_dir = REPO_ROOT / daemon["root"]
    assert worker_dir.is_dir()
    assert (worker_dir / daemon["entrypoint"]).is_file()

    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["requires-python"].startswith(">=3.12")
    entrypoint = pyproject["tool"]["vercel"]["entrypoint"]
    module_path, obj_name = entrypoint.split(":", 1)
    assert obj_name == "app"
    assert (REPO_ROOT / f"{module_path.replace('.', '/')}.py").is_file()
