from fastapi import APIRouter
from app.api.v1.videos import router as videos_router
from app.api.v1.chat import router as chat_router

api_v1_router = APIRouter(prefix="/v1")
api_v1_router.include_router(videos_router)
api_v1_router.include_router(chat_router)

