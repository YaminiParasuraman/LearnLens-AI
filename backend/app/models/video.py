from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base


class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    duration = Column(Float, nullable=True)  # in seconds
    status = Column(String(50), default="uploaded")  # uploaded, processing, ready, failed
    created_at = Column(DateTime, default=datetime.utcnow)

    chunks = relationship("TranscriptChunk", back_populates="video", cascade="all, delete-orphan")


class TranscriptChunk(Base):
    __tablename__ = "transcript_chunks"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    start_time = Column(Float, nullable=False)  # in seconds
    end_time = Column(Float, nullable=False)    # in seconds
    text = Column(Text, nullable=False)
    # Stored as serialized JSON string of float vector, or text for cloud embedding lookup
    embedding = Column(Text, nullable=True)

    video = relationship("Video", back_populates="chunks")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    sender = Column(String(20), nullable=False)  # "user" or "assistant"
    message = Column(Text, nullable=False)
    sources = Column(Text, nullable=True)  # JSON string of referenced timestamps & chunks
    created_at = Column(DateTime, default=datetime.utcnow)

