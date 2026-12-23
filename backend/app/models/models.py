from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Integer, default=1)  # 1 = active, 0 = deactivated
    preferences = Column(Text, nullable=True)  # JSON-serialized user preferences dictionary
    display_name = Column(String(255), nullable=True)
    avatar_data = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    videos = relationship("Video", back_populates="owner", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")


class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, index=True)
    owner_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False)  # in bytes
    mime_type = Column(String(100), nullable=False)
    duration = Column(Float, nullable=True)  # in seconds
    status = Column(String(50), default="Uploaded")  # Video readiness: Uploaded, Processing, Completed, Failed
    error_message = Column(Text, nullable=True)
    transcript_status = Column(String(20), default="pending", nullable=False)
    transcript_error = Column(Text, nullable=True)
    frames_status = Column(String(20), default="pending", nullable=False)
    frames_error = Column(Text, nullable=True)
    ocr_status = Column(String(20), default="pending", nullable=False)
    ocr_error = Column(Text, nullable=True)
    description_status = Column(String(20), default="pending", nullable=False)
    description_error = Column(Text, nullable=True)
    embedding_status = Column(String(20), default="pending", nullable=False)
    embedding_error = Column(Text, nullable=True)
    frame_interval = Column(Integer, default=10, nullable=False)
    source_url = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    owner = relationship("User", back_populates="videos")
    transcripts = relationship("Transcript", back_populates="video", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="video", cascade="all, delete-orphan")
    notes = relationship("StudyNote", back_populates="video", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="video", cascade="all, delete-orphan")
    frames = relationship("VideoFrame", back_populates="video", cascade="all, delete-orphan")
    chunks = relationship("TranscriptChunk", back_populates="video", cascade="all, delete-orphan")
    processing_jobs = relationship("ProcessingJob", back_populates="video", cascade="all, delete-orphan")


class Transcript(Base):
    __tablename__ = "transcripts"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    segment_id = Column(String(50), nullable=True)  # e.g., "#101"
    start_time = Column(Float, nullable=False)  # seconds
    end_time = Column(Float, nullable=False)    # seconds
    text = Column(Text, nullable=False)
    source_type = Column(String(50), default="upload")  # "upload", "youtube_captions", "youtube_audio"
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="transcripts")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    title = Column(String(255), nullable=False, default="Lecture Discussion")
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="conversations")
    user = relationship("User", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False, index=True)
    sender = Column(String(20), nullable=False)  # "user" or "assistant"
    text = Column(Text, nullable=False)
    evidence_timestamp = Column(String(50), nullable=True)  # e.g., "00:45 – 01:10"
    evidence_text = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("Conversation", back_populates="messages")


class StudyNote(Base):
    __tablename__ = "study_notes"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    timestamp = Column(String(50), nullable=False)  # e.g., "00:45"
    section_key = Column(String(100), nullable=True)  # e.g. "introduction", "concepts", "definitions", "examples", "code", "diagrams", "key_points", "summary"
    code_snippet = Column(Text, nullable=True)  # Formatted program code if present
    code_explanation = Column(Text, nullable=True)  # Line-by-line explanation & output
    frame_id = Column(Integer, ForeignKey("video_frames.id"), nullable=True)  # Attached diagram frame reference
    frame_image_url = Column(String(500), nullable=True)  # Direct URL to frame image
    items_json = Column(Text, nullable=True)  # Structured JSON list/dict of subtopics or points
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="notes")
    frame = relationship("VideoFrame")


class Quiz(Base):
    __tablename__ = "quizzes"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    question = Column(Text, nullable=False)
    options = Column(Text, nullable=False)  # JSON string of 4 unique options: [{"id": "A", "text": "..."}, ...]
    correct_answer = Column(String(10), nullable=False)  # "A", "B", "C", or "D"
    explanation = Column(Text, nullable=True)
    source_transcript = Column(Text, nullable=True)  # Supporting transcript quote from lecture
    timestamp = Column(String(50), nullable=True)  # Source timestamp e.g. "02:30"
    question_type = Column(String(50), nullable=True)  # "conceptual", "definition", "application", "code", "diagram", "teacher_explanation"
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="quizzes")


class VideoFrame(Base):
    __tablename__ = "video_frames"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    frame_index = Column(Integer, nullable=False)
    timestamp = Column(Float, nullable=False)  # in seconds: 0.0, 30.0, 60.0...
    timestamp_formatted = Column(String(20), nullable=False)  # "00:00", "00:30"...
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    ocr_text = Column(Text, nullable=True)  # Extracted text from slides/diagrams/code via Tesseract OCR
    visual_description = Column(Text, nullable=True)  # AI-generated description of slide/diagram
    embedding = Column(Text, nullable=True)  # JSON-serialized embedding vector for visual retrieval
    ocr_status = Column(String(20), default="pending", nullable=False)
    ocr_error = Column(Text, nullable=True)
    description_status = Column(String(20), default="pending", nullable=False)
    description_error = Column(Text, nullable=True)
    embedding_status = Column(String(20), default="pending", nullable=False)
    embedding_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    @property
    def image_url(self) -> str:
        return f"/api/videos/{self.video_id}/frames/{self.id}/image"

    video = relationship("Video", back_populates="frames")


class TranscriptChunk(Base):
    __tablename__ = "transcript_chunks"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    start_time = Column(Float, nullable=False)
    end_time = Column(Float, nullable=False)
    timestamp_formatted = Column(String(50), nullable=False)  # e.g., "00:00 – 00:25"
    text = Column(Text, nullable=False)
    embedding = Column(Text, nullable=True)  # JSON-serialized list of floats
    embedding_status = Column(String(20), default="pending", nullable=False)
    embedding_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="chunks")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(30), default="queued", nullable=False)  # queued, processing, completed, failed, cancelled
    current_stage = Column(String(120), default="Queued for processing", nullable=True)
    progress_percent = Column(Integer, default=0, nullable=False)
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    elapsed_seconds = Column(Integer, default=0)
    last_heartbeat_at = Column(DateTime, default=datetime.utcnow)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    worker_id = Column(String(120), nullable=True, index=True)
    lease_expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="processing_jobs")



