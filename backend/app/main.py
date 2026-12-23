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


def _run_startup_init() -> None:
    import logging
    startup_logger = logging.getLogger("uvicorn.error")
    startup_logger.info("Background initialization function entered.")
    startup_logger.info("Database initialization started.")
    Base.metadata.create_all(bind=engine)
    migrate_db_columns()
    startup_logger.info("Database initialization completed.")
    video_processor.recover_interrupted_jobs()
    startup_logger.info("Job recovery completed.")
    if settings.ENVIRONMENT != "production":
        db = SessionLocal()
        try:
            seed_initial_data_if_empty(db)
            startup_logger.info("Initial data seeding completed.")
        finally:
            db.close()
    else:
        startup_logger.info("Skipping initial data seeding in production.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import logging
    startup_logger = logging.getLogger("uvicorn.error")
    startup_logger.info("Lifespan entered.")
    settings.validate_security()
    video_processor.start()
    app.state.startup_ready = False
    app.state.startup_error = None

    async def _init_bg():
        startup_logger.info("Background startup initialization started.")
        try:
            await asyncio.to_thread(_run_startup_init)
            app.state.startup_ready = True
            startup_logger.info("Startup readiness changed to true.")
            try:
                import yt_dlp
                startup_logger.info("yt-dlp version: %s", yt_dlp.version.__version__)
            except Exception:
                pass
            startup_logger.info("Background startup initialization completed.")
        except Exception as exc:
            app.state.startup_error = str(exc)
            startup_logger.exception("Background startup initialization failed: %s", exc)

    init_task = asyncio.create_task(_init_bg())
    startup_logger.info("Background task created.")
    try:
        yield
    finally:
        if not init_task.done():
            init_task.cancel()
            try:
                await init_task
            except asyncio.CancelledError:
                pass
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


@app.middleware("http")
async def startup_readiness_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api") and path != "/api/health":
        if not getattr(app.state, "startup_ready", True):
            import logging
            err = getattr(app.state, "startup_error", None)
            logging.getLogger("learnlens.startup").warning(
                "Returning 503 for %s (startup_ready=False, has_error=%s)",
                path,
                bool(err),
            )
            detail = (
                "Service unavailable due to startup initialization failure."
                if err
                else "Service is initializing. Please retry shortly."
            )
            return JSONResponse(status_code=503, content={"detail": detail})
    return await call_next(request)

# Configure CORS Middleware
_cors_origins = list(dict.fromkeys([
    *settings.CORS_ORIGINS,
    "https://learninglens-beige.vercel.app",
]))
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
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
