from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.app.api.auth import router as auth_router
from apps.api.app.api.exports import router as exports_router
from apps.api.app.api.health import router as health_router
from apps.api.app.api.photos import router as photos_router
from apps.api.app.api.projects import router as projects_router
from apps.api.app.api.uploads import router as uploads_router
from apps.api.app.core.config import settings

app = FastAPI(
    title="Smart Photo Curation Assistant API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(uploads_router, prefix="/api/v1")
app.include_router(photos_router, prefix="/api/v1")
app.include_router(exports_router, prefix="/api/v1")


@app.get("/")
def root() -> dict[str, str]:
    return {"status": "ok", "service": "smart-photo-curation-api"}
