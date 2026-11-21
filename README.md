# Smart Photo Curation Backend

Backend service untuk **Smart Photo Curation Assistant** yang memisahkan HTTP API (`apps/api` di Vercel Functions) dan background inference worker (`apps/worker` di Vercel Daemons) dalam satu repository.

## Struktur Proyek

```text
smart-photo-curation-backend/
├── apps/
│   ├── api/            # FastAPI REST API (Vercel Functions)
│   └── worker/         # Celery Worker + ONNX Runtime (Vercel Daemons, self-contained)
├── docker/
│   └── docker-compose.yml
├── docs/
│   ├── PRD.md
│   └── TDD.md
├── tests/
├── pyproject.toml      # Dependensi ringan FastAPI & konfigurasi Vercel Functions
├── uv.lock
└── vercel.json         # Konfigurasi Vercel Daemons (apps/worker/Dockerfile)
```

## Local Development (`uv` + Python 3.12+)

1. Salin template environment variables:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Buat virtual environment dan sinkronkan dependensi memakai `uv`:
   ```powershell
   uv venv --no-python-downloads --python 3.12 .venv
   uv sync --no-python-downloads --extra dev
   ```
3. Jalankan FastAPI secara lokal:
   ```powershell
   uv run --no-python-downloads --extra dev uvicorn apps.api.main:app --reload
   ```
4. Jalankan smoke tests:
   ```powershell
   uv run --no-python-downloads --extra dev pytest -v
   ```

## Local Development (Docker Compose)

Menjalankan `api`, `worker`, dan `redis` secara bersamaan:
```powershell
docker compose -f docker/docker-compose.yml up --build
```
- API Health Check: `http://localhost:8000/api/v1/health`
- Swagger UI: `http://localhost:8000/docs`

## Deployment (Vercel)

- **Vercel Functions:** Menggunakan `pyproject.toml` di root (`entrypoint = "apps/api/main.py"`) tanpa dependensi ML berat.
- **Vercel Daemons:** Menggunakan `vercel.json` dengan `root = "apps/worker/"` dan `entrypoint = "Dockerfile"`. Untuk menghemat kuota gratis *Provisioned Memory* saat tidak digunakan, scale instance ke `0`:
  ```powershell
  vercel daemons scale celery-worker sin1=0
  ```
