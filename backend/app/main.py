import sys
from pathlib import Path

# Ensure the backend directory is in sys.path so 'app' can always be imported
# whether run directly (python app/main.py), via uvicorn CLI, or in spawned subprocesses.
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.core.config import settings
from app.db.base import Base
from app.db.session import engine, SessionLocal, migrate_db_columns
from app.db.seed import seed_initial_data_if_empty
from app.api.endpoints import router as api_router
from app.api.auth import router as auth_router
import app.models.models  # Ensures all models are imported for table creation


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Create tables on startup and migrate columns
    Base.metadata.create_all(bind=engine)
    migrate_db_columns()
    
    # 2. Seed initial realistic demo data if database is empty
    db = SessionLocal()
    try:
        seed_initial_data_if_empty(db)
    finally:
        db.close()

    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="FastAPI Backend for Video RAG Learning Assistant.",
    version="0.1.0",
    debug=settings.DEBUG,
    lifespan=lifespan
)

# Configure CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global error handler for unexpected errors
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "detail": str(exc) if settings.DEBUG else "An unexpected error occurred."
        }
    )

# Root route
@app.get("/", tags=["Root"])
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
            "chat": "/api/chat"
        }
    }

# Favicon handler
@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    from fastapi import Response
    return Response(status_code=204)

# Convenience alias for health check without /api prefix
@app.get("/health", include_in_schema=False)
async def health_alias():
    return {"status": "healthy", "service": settings.APP_NAME}

# Register API Routers under /api
app.include_router(api_router, prefix="/api")
app.include_router(auth_router, prefix="/api")


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    import uvicorn
    app_dir = str(backend_dir / "app")
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG, reload_dirs=[app_dir] if settings.DEBUG else None)
