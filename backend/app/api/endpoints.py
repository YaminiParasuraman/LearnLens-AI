"""Compatibility exports for the former monolithic API module."""
from app.api.ownership import get_user_video_or_404
from app.api.routers.chat import (
    CHAT_CONTEXT_MESSAGE_LIMIT,
    _format_quiz_questions_for_chat,
    _is_quiz_generation_request,
    _load_recent_conversation_context,
    _log_chat_failure,
    _persist_chat_exchange,
    _safe_question_for_log,
    chat,
    delete_conversation,
    get_conversation_detail,
    list_conversations,
)
from app.api.routers.exports import (
    _export_video_notes,
    export_video_notes_docx,
    export_video_notes_pdf,
)
from app.api.routers.health import get_health
from app.api.routers.helpers import _raise_groq_http_error
from app.api.routers.notes import generate_video_notes, get_video_notes, list_all_notes
from app.api.routers.quizzes import (
    generate_video_quizzes,
    get_video_quizzes,
    list_all_quizzes,
    submit_video_quizzes,
)
from app.api.routers.router import feature_router as router
from app.api.routers.transcripts import get_video_chunks
from app.api.routers.videos import (
    _resolve_frame_image_path,
    delete_video,
    get_frame_image,
    get_video_detail,
    get_video_frames,
    get_video_status,
    issue_media_token,
    list_videos,
    retry_video_processing,
    run_ocr_on_frames,
    search_content,
    stream_video,
    upload_video,
)
from app.api.routers.youtube import add_youtube_video

# Preserve commonly imported service/config attributes for older callers.
from app.api.routers.chat import cloud_ai_service, logger, rag_service
from app.api.routers.videos import ocr_service, settings, video_processor
