import sys
import asyncio
from pathlib import Path

# Add the backend directory for imports after this module is located.
# Uvicorn must use --app-dir backend (or run from backend) to locate app.main.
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
from app.api.routers.router import api_router, system_router
from app.services.video_processor import video_processor
from app.services.ocr_service import ocr_service
import app.models.models  # Ensures all models are imported for table creation


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_security()
    video_processor.start()
    try:
        # 1. Create tables on startup and migrate columns
        Base.metadata.create_all(bind=engine)
        migrate_db_columns()

        # 2. Recover any interrupted background video jobs
        video_processor.recover_interrupted_jobs()

        # 2. Seed initial realistic demo data if database is empty
        db = SessionLocal()
        try:
            seed_initial_data_if_empty(db)
        finally:
            db.close()

        yield
    finally:
        try:
            await asyncio.to_thread(video_processor.shutdown)
        finally:
            try:
                ocr_service.close()
            finally:
                engine.dispose()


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

# Register application and API routers.
app.include_router(system_router)
app.include_router(api_router, prefix="/api")

if __name__ == "__main__":
    import multiprocessing

    if multiprocessing.current_process().name == "MainProcess":
        import uvicorn

        uvicorn.run(app, host=settings.HOST, port=settings.PORT)
