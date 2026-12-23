from fastapi import APIRouter

from app.api.routers.auth import router as auth_router
from app.api.routers.chat import router as chat_router
from app.api.routers.exports import router as exports_router
from app.api.routers.health import api_router as health_api_router
from app.api.routers.health import system_router
from app.api.routers.notes import router as notes_router
from app.api.routers.quizzes import router as quizzes_router
from app.api.routers.transcripts import router as transcripts_router
from app.api.routers.videos import router as videos_router
from app.api.routers.worker import router as worker_router
from app.api.routers.youtube import router as youtube_router

feature_router = APIRouter()
feature_router.include_router(videos_router)
feature_router.include_router(youtube_router)
feature_router.include_router(transcripts_router)
feature_router.include_router(quizzes_router)
feature_router.include_router(notes_router)
feature_router.include_router(chat_router)
feature_router.include_router(exports_router)
feature_router.include_router(health_api_router)
feature_router.include_router(worker_router)

api_router = APIRouter()
api_router.include_router(feature_router)
api_router.include_router(auth_router)
