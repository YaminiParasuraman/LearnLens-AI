from pydantic import BaseModel, Field
from typing import Optional, List, Any, Dict, Union
from datetime import datetime


# ─── Authentication Schemas ───────────────────────────────

class UserCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    is_active: int
    preferences: Optional[str] = None
    display_name: Optional[str] = None
    avatar_data: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    display_name: Optional[str] = None
    avatar_data: Optional[str] = None


class UserPasswordUpdate(BaseModel):
    current_password: str
    new_password: str


class UserPreferencesUpdate(BaseModel):
    preferences: Dict[str, Any]


class UserDeleteRequest(BaseModel):
    password: str
    confirmation: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ─── Content Schemas ─────────────────────────────────────

class TranscriptResponse(BaseModel):
    id: int
    video_id: int
    segment_id: Optional[str] = None
    start_time: float
    end_time: float
    text: str
    source_type: Optional[str] = "upload"
    created_at: datetime

    class Config:
        from_attributes = True


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender: str
    text: str
    evidence_timestamp: Optional[str] = None
    evidence_text: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    id: int
    video_id: int
    user_id: Optional[int] = None
    title: str
    created_at: datetime
    messages: List[MessageResponse] = []

    class Config:
        from_attributes = True


class StudyNoteResponse(BaseModel):
    id: int
    video_id: int
    title: str
    description: str
    timestamp: str
    section_key: Optional[str] = None
    code_snippet: Optional[str] = None
    code_explanation: Optional[str] = None
    frame_id: Optional[int] = None
    frame_image_url: Optional[str] = None
    items_json: Optional[Any] = None
    created_at: datetime

    class Config:
        from_attributes = True


class QuizResponse(BaseModel):
    id: int
    video_id: int
    question: str
    options: Any  # List or parsed string
    correct_answer: str
    explanation: Optional[str] = None
    source_transcript: Optional[str] = None
    timestamp: Optional[str] = None
    question_type: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class QuizAnswerItem(BaseModel):
    quiz_id: int
    selected_option: str


class QuizSubmissionRequest(BaseModel):
    answers: Union[List[QuizAnswerItem], Dict[str, str]]


class QuizEvaluationResult(BaseModel):
    quiz_id: int
    question: str
    selected_option: Optional[str] = None
    correct_answer: str
    is_correct: bool
    explanation: Optional[str] = None


class QuizSubmissionResponse(BaseModel):
    score: int
    total: int
    percentage: float
    results: List[QuizEvaluationResult]


class VideoFrameResponse(BaseModel):
    id: int
    video_id: int
    frame_index: int
    timestamp: float
    timestamp_formatted: str
    filename: str
    image_url: Optional[str] = None
    ocr_text: Optional[str] = None
    visual_description: Optional[str] = None
    ocr_status: str = "pending"
    ocr_error: Optional[str] = None
    description_status: str = "pending"
    description_error: Optional[str] = None
    embedding_status: str = "pending"
    embedding_error: Optional[str] = None

    class Config:
        from_attributes = True


class VideoResponse(BaseModel):
    id: int
    owner_user_id: Optional[int] = None
    title: str
    filename: str
    file_size: int
    mime_type: str
    duration: Optional[float] = None
    status: str
    error_message: Optional[str] = None
    transcript_status: str = "pending"
    transcript_error: Optional[str] = None
    frames_status: str = "pending"
    frames_error: Optional[str] = None
    ocr_status: str = "pending"
    ocr_error: Optional[str] = None
    description_status: str = "pending"
    description_error: Optional[str] = None
    embedding_status: str = "pending"
    embedding_error: Optional[str] = None
    frame_interval: int = 10
    source_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class YouTubeVideoRequest(BaseModel):
    url: str
    title: Optional[str] = None
    frame_interval: Optional[int] = Field(default=10, ge=1, le=120)


class VideoDetailResponse(VideoResponse):
    transcripts: List[TranscriptResponse] = []
    conversations: List[ConversationResponse] = []
    notes: List[StudyNoteResponse] = []
    quizzes: List[QuizResponse] = []
    frames: List[VideoFrameResponse] = []


class HealthResponse(BaseModel):
    status: str
    app: str
    database: str
    max_upload_size_mb: int
    storage_path: str


class TranscriptChunkResponse(BaseModel):
    id: int
    video_id: int
    chunk_index: int
    start_time: float
    end_time: float
    timestamp_formatted: str
    text: str

    class Config:
        from_attributes = True


class ChatRequest(BaseModel):
    video_id: int
    question: str
    top_k: Optional[int] = 3
    conversation_id: Optional[int] = None
    answer_style: Optional[str] = None
    answer_length: Optional[str] = None
    show_timestamps: Optional[bool] = None
    show_transcript_evidence: Optional[bool] = None
    show_visual_evidence: Optional[bool] = None
    language: Optional[str] = None
    response_format: Optional[str] = None
    learning_mode: Optional[str] = None
    include_examples: Optional[bool] = None
    include_code_examples: Optional[bool] = None
    explain_technical_terms: Optional[bool] = None


class ChatSourceResponse(BaseModel):
    source_id: Optional[str] = None
    chunk_id: int
    video_id: int
    video_title: str
    start_time: float
    end_time: float
    timestamp: str
    text: str
    relevance_score: Optional[float] = None


class VisualEvidenceResponse(BaseModel):
    frame_id: int
    frame_index: int
    video_id: Optional[int] = None
    timestamp: float
    timestamp_formatted: str
    image_url: str
    visual_description: str
    ocr_text: Optional[str] = None
    relevance_score: Optional[float] = None


class ChatResponse(BaseModel):
    answer: str
    explanation: str
    evidence: str
    timestamp: str
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    video_title: str
    sources: List[ChatSourceResponse] = []
    found_in_lecture: bool = True
    conversation_id: Optional[int] = None
    message_id: Optional[int] = None
    visual_evidence: Optional[VisualEvidenceResponse] = None


