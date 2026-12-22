import shutil

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.models import ProcessingJob
from app.schemas.schemas import HealthResponse

router = APIRouter()
api_router = APIRouter()


@router.get("/", tags=["Root"])
async def root():
    return {
        "message": "Welcome to Video RAG Learning Assistant API",
        "status": "online",
        "documentation": "/docs",
        "endpoints": {
            "health": "/api/health",
            "videos": "/api/videos",
            "upload_video": "/api/videos/upload",
            "notes": "/api/notes",
            "conversations": "/api/conversations",
            "quizzes": "/api/quizzes",
            "chat": "/api/chat",
        },
    }


@router.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)


@router.get("/health", include_in_schema=False)
async def health_alias():
    db_ok = False
    queue_stats = {"queued": 0, "processing": 0, "failed": 0}
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        queue_stats = {
            "queued": db.query(ProcessingJob)
            .filter(ProcessingJob.status.in_(["queued", "retry_scheduled"]))
            .count(),
            "processing": db.query(ProcessingJob)
            .filter(ProcessingJob.status == "processing")
            .count(),
            "failed": db.query(ProcessingJob)
            .filter(ProcessingJob.status == "failed")
            .count(),
        }
    except Exception:
        db_ok = False
    finally:
        db.close()

    disk_free_gb = None
    try:
        usage = shutil.disk_usage(settings.UPLOAD_DIR)
        disk_free_gb = round(usage.free / (1024**3), 2)
    except Exception:
        pass

    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "database": "ok" if db_ok else "error",
        "disk_free_gb": disk_free_gb,
        "job_queue": queue_stats,
    }


@api_router.get("/health", response_model=HealthResponse, tags=["Health"])
async def get_health():
    """Health check endpoint displaying server and storage limits."""
    from app.db.session import IS_SQLITE
    return HealthResponse(
        status="healthy",
        app=settings.APP_NAME,
        database="sqlite" if IS_SQLITE else "postgresql",
        max_upload_size_mb=settings.MAX_UPLOAD_SIZE_MB,
        storage_path=str(settings.upload_path),
    )


system_router = router

