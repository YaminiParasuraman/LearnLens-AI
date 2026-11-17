from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class TranscriptChunkResponse(BaseModel):
    id: int
    start_time: float
    end_time: float
    text: str

    class Config:
        from_attributes = True


class VideoBase(BaseModel):
    title: str


class VideoCreate(VideoBase):
    pass


class VideoResponse(VideoBase):
    id: int
    file_path: str
    duration: Optional[float] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class VideoDetailResponse(VideoResponse):
    chunks: List[TranscriptChunkResponse] = []

