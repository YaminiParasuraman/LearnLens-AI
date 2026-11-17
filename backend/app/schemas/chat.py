from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class CitationSource(BaseModel):
    chunk_id: int
    start_time: float
    end_time: float
    text_snippet: str


class ChatQueryRequest(BaseModel):
    video_id: int
    question: str


class ChatQueryResponse(BaseModel):
    answer: str
    sources: List[CitationSource] = []


class ChatMessageResponse(BaseModel):
    id: int
    video_id: int
    sender: str
    message: str
    sources: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

