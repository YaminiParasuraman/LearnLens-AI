import logging
import os
import json
import re
import shutil
from io import BytesIO
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, NoReturn, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.core.config import settings
from app.models.models import (
    Video,
    Transcript,
    Conversation,
    Message,
    StudyNote,
    Quiz,
    VideoFrame,
    TranscriptChunk,
    ProcessingJob,
    User,
)
from app.schemas.schemas import (
    VideoResponse,
    VideoDetailResponse,
    VideoFrameResponse,
    YouTubeVideoRequest,
    StudyNoteResponse,
    ConversationResponse,
    QuizResponse,
    QuizSubmissionRequest,
    QuizSubmissionResponse,
    QuizEvaluationResult,
    HealthResponse,
    TranscriptChunkResponse,
    ChatRequest,
    ChatResponse,
    ChatSourceResponse,
    VisualEvidenceResponse,
)
from app.utils.ffmpeg import get_video_duration, format_seconds
from app.utils.frame_paths import resolve_frame_image_path
from app.services.video_processor import video_processor
from app.services.rag_service import rag_service
from app.services.ai_service import (
    GroqAPIError,
    cloud_ai_service,
    question_requests_visual_evidence,
)
from app.services.ocr_service import ocr_service
from app.services.study_frame_filter import select_educational_frames
from app.services.study_notes_export import build_docx, build_pdf, safe_filename

router = APIRouter()
logger = logging.getLogger(__name__)

CHAT_CONTEXT_MESSAGE_LIMIT = 4


def _safe_question_for_log(question: str, limit: int = 200) -> str:
    value = " ".join((question or "").split())
    value = re.sub(
        r"(?i)\b(?:gsk_[A-Za-z0-9_-]+|AIza[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{16,})\b",
        "[REDACTED]",
        value,
    )
    value = re.sub(
        r"(?i)\b(api[_ -]?key|access[_ -]?token|password|secret)\b\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        value,
    )
    return value[:limit]


def _load_recent_conversation_context(db: Session, conversation_id: int) -> List[Dict[str, str]]:
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(CHAT_CONTEXT_MESSAGE_LIMIT)
        .all()
    )
    messages.reverse()
    return [{"sender": message.sender, "text": message.text} for message in messages]


def _is_quiz_generation_request(question: str) -> bool:
    starts_with_action = re.match(
        r"^\s*(?:(?:please|can you|could you)\s+)?(?:generate|create|make|build)\b",
        question,
        flags=re.IGNORECASE,
    )
    requests_questions = re.search(
        r"\b(?:questions?|quiz|mcqs?|multiple[\s-]?choice)\b",
        question,
        flags=re.IGNORECASE,
    )
    return bool(starts_with_action and requests_questions)


def _format_quiz_questions_for_chat(quiz_items: List[Quiz]) -> Optional[str]:
    formatted_questions = []
    for quiz in quiz_items:
        question = str(getattr(quiz, "question", "") or "").strip()
        if not question:
            continue

        options = getattr(quiz, "options", [])
        if isinstance(options, str):
            try:
                options = json.loads(options)
            except json.JSONDecodeError:
                options = []
        if isinstance(options, dict):
            options = list(options.items())
        if not isinstance(options, list):
            options = []

        lines = [f"{len(formatted_questions) + 1}. {question}"]
        for index, option in enumerate(options):
            if isinstance(option, dict):
                option_id = str(option.get("id") or chr(65 + index)).strip()
                option_text = str(option.get("text") or "").strip()
            elif isinstance(option, (list, tuple)) and len(option) == 2:
                option_id = str(option[0]).strip()
                option_text = str(option[1]).strip()
            else:
                option_id = chr(65 + index)
                option_text = str(option).strip()
            if option_text:
                lines.append(f"   {option_id}. {option_text}")
        formatted_questions.append("\n".join(lines))

    if not formatted_questions:
        return None
    return (
        f"I generated {len(formatted_questions)} practice questions from this video. "
        "Correct answers are hidden so you can test yourself. You can also take this quiz "
        "in the Quiz Generator.\n\n"
        + "\n\n".join(formatted_questions)
    )


def _persist_chat_exchange(
    db: Session,
    conversation: Optional[Conversation],
    current_user: User,
    video_id: int,
    video_title: str,
    question: str,
    ai_result: Dict[str, Any],
    include_timestamps: bool,
    include_transcript_evidence: bool,
):
    if not conversation:
        conversation = Conversation(
            user_id=current_user.id,
            video_id=video_id,
            title=f"Chat on {video_title}",
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    user_message = Message(
        conversation_id=conversation.id,
        sender="user",
        text=question,
    )
    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    found = ai_result.get("found_in_lecture", True)
    assistant_message = Message(
        conversation_id=conversation.id,
        sender="assistant",
        text=ai_result.get("answer", ""),
        evidence_timestamp=ai_result.get("primary_timestamp")
        if include_timestamps and found
        else None,
        evidence_text=ai_result.get("primary_evidence")
        if include_transcript_evidence and found
        else None,
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)
    return conversation, assistant_message


def _raise_groq_http_error(error: GroqAPIError) -> NoReturn:
    http_status = error.status_code if error.status_code in (429, 503) else 502
    raise HTTPException(status_code=http_status, detail=str(error)) from error


def _log_chat_failure(
    stage: str,
    error: Exception,
    video_id: Optional[int] = None,
) -> None:
    operation = getattr(error, "operation", None)
    model = getattr(error, "model", None)
    status_code = getattr(error, "status_code", None)
    request_id = getattr(error, "request_id", None)
    provider_error = getattr(error, "provider_message", None)
    stage_by_operation = {
        "Question interpretation": "question interpretation",
        "RAG evidence verification": "RAG evidence verification",
        "RAG answer": "RAG answer generation",
        "RAG answer grounding verification": "RAG answer grounding verification",
    }
    failure_stage = stage_by_operation.get(operation, stage)
    safe_detail = provider_error or "details omitted to protect request data"
    safe_traceback_error = RuntimeError(
        f"{type(error).__name__}: {safe_detail}"
    )
    logger.error(
        "Chat pipeline failed video_id=%s stage=%s operation=%s selected_model=%s "
        "exception_class=%s provider_status_code=%s request_id=%s provider_error=%s",
        video_id,
        failure_stage,
        operation,
        model,
        type(error).__name__,
        status_code,
        request_id,
        safe_detail,
        exc_info=(
            type(safe_traceback_error),
            safe_traceback_error,
            error.__traceback__,
        ),
    )


# ─── Frame Image Endpoint ────────────────────────────────────────
@router.get("/videos/{video_id}/frames/{frame_id}/image", tags=["Frames"])  # type: ignore[arg-type]
async def get_frame_image(
    video_id: int,
    frame_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Serve the image file for a specific video frame.
    The endpoint checks that the video belongs to the authenticated user and that the frame exists.
    It returns a FileResponse with the image/jpeg mime type.
    """
    # Verify ownership of the video
    video = get_user_video_or_404(video_id, current_user, db)
    # Retrieve the frame belonging to this video
    frame = (
        db.query(VideoFrame)
        .filter(VideoFrame.id == frame_id, VideoFrame.video_id == video.id)
        .first()
    )
    if not frame:
        actual_frame = (
            db.query(VideoFrame)
            .filter(VideoFrame.id == frame_id)
            .first()
        )
        if actual_frame:
            logger.warning(
                "Frame image request video mismatch requested_video_id=%s "
                "frame_id=%s actual_video_id=%s",
                video.id,
                frame_id,
                actual_frame.video_id,
            )
        else:
            logger.info(
                "Frame image request missing frame record video_id=%s frame_id=%s",
                video.id,
                frame_id,
            )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Frame not found")
    image_path = _resolve_frame_image_path(frame, video)
    if image_path is None:
        logger.warning(
            "Frame image file missing video_id=%s frame_id=%s stored_path_is_set=%s",
            video.id,
            frame.id,
            bool(frame.file_path),
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image file not found")
    return FileResponse(str(image_path), media_type="image/jpeg")


def _resolve_frame_image_path(frame: VideoFrame, video: Video) -> Optional[Path]:
    return resolve_frame_image_path(
        frame.file_path,
        frame.filename,
        video.id,
        video.owner_user_id,
    )


def get_user_video_or_404(video_id: int, user: User, db: Session) -> Video:
    """Helper to verify that a video exists and belongs to the authenticated user."""
    video = db.query(Video).filter(Video.id == video_id).first()
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with id {video_id} not found.",
        )
    if video.owner_user_id is not None and video.owner_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this video.",
        )
    return video

@router.get("/health", response_model=HealthResponse, tags=["Health"])
async def get_health():
    """Health check endpoint displaying server and storage limits."""
    return HealthResponse(
        status="healthy",
        app=settings.APP_NAME,
        database="sqlite",
        max_upload_size_mb=settings.MAX_UPLOAD_SIZE_MB,
        storage_path=str(settings.upload_path),
    )

@router.get("/search", tags=["Search"])
async def search_content(
    q: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search the authenticated user's videos, transcripts, OCR, and study notes."""
    query = q.strip()
    if not query:
        return {"results": []}

    pattern = f"%{query}%"
    results = []

    def add_result(result_type, video, preview, timestamp=None):
        results.append({
            "type": result_type,
            "video_id": video.id,
            "video_title": video.title,
            "preview": " ".join((preview or "").split())[:240],
            "timestamp_formatted": timestamp,
        })

    videos = (
        db.query(Video)
        .filter(Video.owner_user_id == current_user.id, Video.title.ilike(pattern))
        .order_by(Video.created_at.desc())
        .limit(5)
        .all()
    )
    for video in videos:
        add_result("video", video, video.title)

    transcripts = (
        db.query(Transcript, Video)
        .join(Video, Transcript.video_id == Video.id)
        .filter(Video.owner_user_id == current_user.id, Transcript.text.ilike(pattern))
        .order_by(Video.created_at.desc(), Transcript.start_time.asc())
        .limit(5)
        .all()
    )
    for transcript, video in transcripts:
        add_result("transcript", video, transcript.text, format_seconds(transcript.start_time))

    frames = (
        db.query(VideoFrame, Video)
        .join(Video, VideoFrame.video_id == Video.id)
        .filter(
            Video.owner_user_id == current_user.id,
            or_(
                VideoFrame.ocr_text.ilike(pattern),
                VideoFrame.visual_description.ilike(pattern),
            ),
        )
        .order_by(Video.created_at.desc(), VideoFrame.timestamp.asc())
        .limit(5)
        .all()
    )
    for frame, video in frames:
        preview = frame.ocr_text or frame.visual_description or ""
        add_result("ocr", video, preview, frame.timestamp_formatted)

    notes = (
        db.query(StudyNote, Video)
        .join(Video, StudyNote.video_id == Video.id)
        .filter(
            Video.owner_user_id == current_user.id,
            or_(
                StudyNote.title.ilike(pattern),
                StudyNote.description.ilike(pattern),
                StudyNote.code_snippet.ilike(pattern),
                StudyNote.code_explanation.ilike(pattern),
            ),
        )
        .order_by(Video.created_at.desc(), StudyNote.created_at.desc())
        .limit(5)
        .all()
    )
    for note, video in notes:
        add_result("note", video, f"{note.title}: {note.description}", note.timestamp)

    return {"results": results}

@router.get("/videos", response_model=List[VideoResponse], tags=["Videos"])
async def list_videos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve all videos owned by the authenticated user, ordered by most recent."""
    videos = (
        db.query(Video)
        .filter(Video.owner_user_id == current_user.id)
        .order_by(Video.created_at.desc())
        .all()
    )
    return videos

@router.get("/videos/{video_id}", response_model=VideoDetailResponse, tags=["Videos"])
async def get_video_detail(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve a single video with all transcripts, notes, quizzes, and extracted frames after verifying ownership."""
    video = get_user_video_or_404(video_id, current_user, db)
    return video


# ─── Upload Video ────────────────────────────────────────
@router.post("/videos/upload", response_model=VideoResponse, status_code=status.HTTP_201_CREATED, tags=["Videos"])
async def upload_video(
    file: UploadFile = File(...),
    frame_interval: int = Form(default=10, ge=1, le=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a video file, persist it to disk, and kick off background processing."""
    # Validate extension
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(settings.ALLOWED_EXTENSIONS)}"
        )

    # Save file to disk
    upload_dir = settings.upload_path / str(current_user.id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r'[^\w\-.]', '_', file.filename or "video.mp4")
    dest = upload_dir / safe_name

    # Avoid overwriting by appending timestamp
    if dest.exists():
        stem = dest.stem
        dest = upload_dir / f"{stem}_{int(datetime.utcnow().timestamp())}{ext}"

    file_size = 0
    with open(dest, "wb") as buf:
        while True:
            chunk = await file.read(1024 * 1024)  # 1 MB chunks
            if not chunk:
                break
            file_size += len(chunk)
            if file_size > settings.max_upload_bytes:
                buf.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File exceeds maximum upload size of {settings.MAX_UPLOAD_SIZE_MB} MB."
                )
            buf.write(chunk)

    title = Path(file.filename or "Untitled").stem.replace("_", " ").replace("-", " ").title()

    video = Video(
        owner_user_id=current_user.id,
        title=title,
        filename=safe_name,
        file_path=str(dest),
        file_size=file_size,
        mime_type=file.content_type or "video/mp4",
        duration=None,
        status="Uploaded",
        transcript_status="pending",
        frames_status="pending",
        frame_interval=frame_interval,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    # Start background processing
    video_processor.process_video_task(video.id, frame_interval=frame_interval)

    return video


# ─── Add YouTube Video ────────────────────────────────────
@router.post("/videos/youtube", response_model=VideoResponse, status_code=status.HTTP_201_CREATED, tags=["Videos"])
async def add_youtube_video(
    request: YouTubeVideoRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Register a YouTube video by URL and start background processing."""
    from app.services.youtube_service import extract_youtube_video_id

    yt_id = extract_youtube_video_id(request.url)
    if not yt_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid YouTube URL. Please provide a valid youtube.com or youtu.be link."
        )

    title = request.title or f"YouTube Lecture ({yt_id})"

    video = Video(
        owner_user_id=current_user.id,
        title=title,
        filename=f"youtube_{yt_id}",
        file_path=request.url,
        file_size=0,
        mime_type="video/youtube",
        source_url=request.url,
        status="Uploaded",
        transcript_status="pending",
        frames_status="pending",
        frame_interval=request.frame_interval or 10,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    # Start background processing
    video_processor.process_video_task(video.id, frame_interval=request.frame_interval or 10)

    return video


# ─── Delete Video ────────────────────────────────────────
@router.delete("/videos/{video_id}", tags=["Videos"])
async def delete_video(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a video and all its associated data (transcripts, notes, quizzes, frames, conversations, chunks, jobs)."""
    video = get_user_video_or_404(video_id, current_user, db)

    # Delete conversation messages first (child of conversations)
    conv_ids = [c.id for c in db.query(Conversation.id).filter(Conversation.video_id == video_id).all()]
    if conv_ids:
        db.query(Message).filter(Message.conversation_id.in_(conv_ids)).delete(synchronize_session=False)

    # Delete all related records
    db.query(Conversation).filter(Conversation.video_id == video_id).delete(synchronize_session=False)
    db.query(StudyNote).filter(StudyNote.video_id == video_id).delete(synchronize_session=False)
    db.query(Quiz).filter(Quiz.video_id == video_id).delete(synchronize_session=False)
    db.query(TranscriptChunk).filter(TranscriptChunk.video_id == video_id).delete(synchronize_session=False)
    db.query(Transcript).filter(Transcript.video_id == video_id).delete(synchronize_session=False)
    db.query(VideoFrame).filter(VideoFrame.video_id == video_id).delete(synchronize_session=False)
    db.query(ProcessingJob).filter(ProcessingJob.video_id == video_id).delete(synchronize_session=False)

    # Delete frame image files from disk
    user_folder = str(video.owner_user_id) if video.owner_user_id else "global"
    frames_dir = settings.frames_path / user_folder / str(video_id)
    if frames_dir.exists():
        shutil.rmtree(frames_dir, ignore_errors=True)

    # Delete the video file from disk (skip for YouTube-only entries)
    video_file = Path(video.file_path)
    if video_file.is_file():
        try:
            video_file.unlink()
        except Exception:
            pass

    # Delete the video record itself
    db.delete(video)
    db.commit()

    return {"message": f"Video '{video.title}' and all associated data deleted successfully.", "video_id": video_id}


# ─── Retry Video Processing ────────────────────────────────
@router.post("/videos/{video_id}/retry", tags=["Videos"])
async def retry_video_processing(
    video_id: int,
    frame_interval: int = Form(default=10, ge=1, le=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Re-trigger processing for a failed or stuck video."""
    video = get_user_video_or_404(video_id, current_user, db)

    if video.status == "Completed":
        transcript_count = (
            db.query(Transcript)
            .filter(Transcript.video_id == video_id)
            .count()
        )
        frame_count = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .count()
        )
        transcript_missing = (
            transcript_count == 0
            or video.transcript_status != "ready"
            or video.embedding_status != "ready"
        )
        frames_missing = (
            frame_count == 0
            or video.frames_status != "ready"
            or int(video.frame_interval or 10) != frame_interval
        )

        frame_stage_failure = (
            video.ocr_status in ("failed", "partial", "pending", "processing")
            or video.description_status in ("failed", "partial", "pending", "processing")
            or db.query(VideoFrame.id).filter(
                VideoFrame.video_id == video_id,
                VideoFrame.embedding_status.in_(("failed", "pending", "processing")),
            ).first() is not None
        )

        if transcript_missing:
            video.status = "Uploaded"
            video.error_message = None
            if transcript_count == 0:
                video.transcript_status = "pending"
                video.transcript_error = None
            if frames_missing:
                video.frames_status = "pending"
                video.frames_error = None
                video.frame_interval = frame_interval
            db.commit()
            retry_interval = (
                frame_interval if frames_missing else int(video.frame_interval or 10)
            )
            video_processor.process_video_task(
                video_id,
                frame_interval=retry_interval,
                retry_failed=True,
            )
            return {
                "message": f"Transcript and embedding resources for '{video.title}' are being recovered.",
                "video_id": video_id,
                "status": "Uploaded",
                "transcript_status": video.transcript_status,
                "embedding_status": "processing",
                "frames_status": "processing" if frames_missing else "ready",
                "frame_interval": retry_interval,
            }

        if frames_missing:
            try:
                started = video_processor.reextract_video_frames(
                    video_id,
                    frame_interval,
                )
            except ValueError as error:
                return {
                    "message": str(error),
                    "video_id": video_id,
                    "status": video.status,
                    "frames_status": video.frames_status,
                    "frame_interval": video.frame_interval,
                    "already_processing": True,
                }
            if not started:
                return {
                    "message": "Frame extraction is already running for this video.",
                    "video_id": video_id,
                    "status": video.status,
                    "frames_status": video.frames_status,
                    "frame_interval": video.frame_interval,
                    "already_processing": True,
                }
            return {
                "message": f"Frames for '{video.title}' are being re-extracted.",
                "video_id": video_id,
                "status": "Completed",
                "frames_status": "processing",
                "frame_interval": max(1, min(120, frame_interval)),
            }

        if frame_stage_failure:
            video.status = "Uploaded"
            video.error_message = None
            db.commit()
            video_processor.process_video_task(
                video_id,
                frame_interval=video.frame_interval,
                retry_failed=True,
            )
            return {
                "message": f"Failed frame-processing stages for '{video.title}' are being resumed.",
                "video_id": video_id,
                "status": "Uploaded",
                "transcript_status": video.transcript_status,
                "frames_status": video.frames_status,
                "ocr_status": video.ocr_status,
                "description_status": video.description_status,
                "embedding_status": video.embedding_status,
                "frame_interval": video.frame_interval,
            }

        return {
            "message": f"Video '{video.title}' and its required resources are already ready.",
            "video_id": video_id,
            "status": "Completed",
            "transcript_status": video.transcript_status,
            "frames_status": video.frames_status,
            "ocr_status": video.ocr_status,
            "description_status": video.description_status,
            "embedding_status": video.embedding_status,
            "frame_interval": video.frame_interval,
            "already_processing": False,
        }

    # Retry only failed work; keep successful transcript/frame resources intact.
    if video.status == "Failed":
        video.status = "Uploaded"
        video.error_message = None
    if video.transcript_status == "failed":
        video.transcript_status = "pending"
        video.transcript_error = None
    if video.frames_status == "failed":
        video.frames_status = "pending"
        video.frames_error = None
        video.frame_interval = frame_interval
    db.commit()

    # Re-queue the processing task
    retry_interval = (
        frame_interval
        if video.frames_status != "ready"
        else video.frame_interval
    )
    video_processor.process_video_task(
        video.id,
        frame_interval=retry_interval,
        retry_failed=True,
    )

    return {"message": f"Video '{video.title}' has been re-queued for processing.", "video_id": video_id, "status": "Uploaded"}


# ─── Video Frames ────────────────────────────────────────
@router.get("/videos/{video_id}/frames", response_model=List[VideoFrameResponse], tags=["Frames"])
async def get_video_frames(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve all extracted frames for a video belonging to the user."""
    video = get_user_video_or_404(video_id, current_user, db)
    frames = (
        db.query(VideoFrame)
        .filter(VideoFrame.video_id == video.id)
        .order_by(VideoFrame.frame_index.asc())
        .all()
    )
    return frames


# ─── Run OCR on Frames ────────────────────────────────────
@router.post("/videos/{video_id}/frames/ocr", tags=["Frames"])
async def run_ocr_on_frames(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run Tesseract OCR on all extracted frames for a video."""
    video = get_user_video_or_404(video_id, current_user, db)

    frames = (
        db.query(VideoFrame)
        .filter(VideoFrame.video_id == video.id)
        .order_by(VideoFrame.frame_index.asc())
        .all()
    )
    if not frames:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No frames found for this video. Process the video first."
        )

    if not ocr_service.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tesseract OCR engine is not available on this server."
        )

    ocr_count = 0
    for frame in frames:
        f_path = Path(frame.file_path)
        extracted = ocr_service.extract_text_from_frame(f_path)
        frame.ocr_text = extracted
        frame.embedding = None
        if extracted:
            ocr_count += 1

    db.commit()
    try:
        rag_service.index_video_frames(video.id, db)
    except Exception as indexing_error:
        db.rollback()
        logger.exception("OCR was saved, but frame indexing failed for video %s", video.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OCR was saved, but visual evidence indexing failed.",
        ) from indexing_error

    return {
        "message": f"OCR completed on {len(frames)} frames. Text detected on {ocr_count} frames.",
        "video_id": video_id,
        "total_frames": len(frames),
        "ocr_detected": ocr_count,
    }


# ─── Video Stream ────────────────────────────────────────
@router.get("/videos/{video_id}/stream", tags=["Videos"])
async def stream_video(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream a video file for playback. Supports range requests for seeking."""
    video = get_user_video_or_404(video_id, current_user, db)

    video_path = Path(video.file_path)
    if not video_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video file not found on disk.")

    return FileResponse(
        str(video_path),
        media_type=video.mime_type or "video/mp4",
        filename=video.filename,
    )


@router.get("/videos/{video_id}/status", tags=["Videos"])
async def get_video_status(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve current processing status for an owned video."""
    video = get_user_video_or_404(video_id, current_user, db)
    frames_count = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).count()
    transcripts_count = (
        db.query(Transcript)
        .filter(Transcript.video_id == video_id)
        .count()
    )
    ocr_frames_count = (
        db.query(VideoFrame)
        .filter(
            VideoFrame.video_id == video_id,
            VideoFrame.ocr_text.isnot(None),
            VideoFrame.ocr_text != "",
        )
        .count()
    )
    from datetime import timezone
    from app.models.models import ProcessingJob

    job = (
        db.query(ProcessingJob)
        .filter(ProcessingJob.video_id == video_id)
        .order_by(ProcessingJob.id.desc())
        .first()
    )
    now_utc = datetime.now(timezone.utc)
    if job and job.started_at:
        started_at = job.started_at.replace(tzinfo=timezone.utc)
    elif video.created_at:
        started_at = video.created_at.replace(tzinfo=timezone.utc)
    else:
        started_at = now_utc
    job_status = (
        job.status
        if job
        else (
            "queued"
            if video.status == "Uploaded"
            else "processing"
            if video.status == "Processing"
            else "completed"
            if video.status == "Completed"
            else "failed"
        )
    )
    if job_status in ("completed", "failed", "cancelled") and job and job.elapsed_seconds is not None:
        elapsed = max(0, int(job.elapsed_seconds))
    elif job_status == "processing":
        elapsed = max(0, int((now_utc - started_at).total_seconds()))
    else:
        elapsed = 0
    last_hb = (
        job.last_heartbeat_at.replace(tzinfo=timezone.utc) if (job and job.last_heartbeat_at) else started_at
    )
    seconds_since_hb = max(0, int((now_utc - last_hb).total_seconds()))
    is_stuck = job_status == "processing" and seconds_since_hb > 180
    current_stage = (
        job.current_stage
        if (job and job.current_stage)
        else "Queued for processing"
        if video.status == "Uploaded"
        else "Extracting audio"
        if video.status == "Processing"
        else "Processing completed"
        if video.status == "Completed"
        else "Processing failed"
    )
    progress_percent = (
        100
        if job_status == "completed"
        else max(0, min(99, int(job.progress_percent or 0)))
        if job
        else 0
    )
    return {
        "video_id": video_id,
        "status": job_status,
        "video_status": video.status,
        "transcript_status": getattr(video, "transcript_status", "ready"),
        "transcript_error": getattr(video, "transcript_error", None),
        "frames_status": getattr(video, "frames_status", "ready"),
        "frames_error": getattr(video, "frames_error", None),
        "ocr_status": getattr(video, "ocr_status", "pending"),
        "ocr_error": getattr(video, "ocr_error", None),
        "description_status": getattr(video, "description_status", "pending"),
        "description_error": getattr(video, "description_error", None),
        "embedding_status": getattr(video, "embedding_status", "pending"),
        "embedding_error": getattr(video, "embedding_error", None),
        "frame_interval": getattr(video, "frame_interval", 10),
        "current_stage": current_stage,
        "progress_percent": progress_percent,
        "elapsed_seconds": elapsed,
        "processing_started_at": job.started_at.isoformat() if job and job.started_at else None,
        "frames_extracted": frames_count,
        "transcripts_extracted": transcripts_count,
        "ocr_frames_extracted": ocr_frames_count,
        "is_stuck": is_stuck,
        "error_message": (job.error_message if job and job.error_message else video.error_message),
    }

# ─── Conversations ────────────────────────────────────────
@router.get("/conversations", response_model=List[ConversationResponse], tags=["Conversations"])
async def list_conversations(
    video_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List conversations for the authenticated user, optionally filtered by video_id."""
    query = db.query(Conversation).filter(Conversation.user_id == current_user.id)
    if video_id is not None:
        query = query.filter(Conversation.video_id == video_id)
    return query.all()


# ─── Quizzes (All) ────────────────────────────────────────
@router.get("/quizzes", response_model=List[QuizResponse], tags=["Quizzes"])
async def list_all_quizzes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all quizzes for the authenticated user across all their videos."""
    query = (
        db.query(Quiz)
        .join(Video)
        .filter(Video.owner_user_id == current_user.id)
    )
    return query.all()


# ─── Notes (All) ────────────────────────────────────────
@router.get("/notes", response_model=List[StudyNoteResponse], tags=["Notes"])
async def list_all_notes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all study notes for the authenticated user across all videos."""
    query = (
        db.query(StudyNote)
        .join(Video)
        .filter(Video.owner_user_id == current_user.id)
    )
    return query.all()



# ─── Video Notes ────────────────────────────────────────
@router.get("/videos/{video_id}/notes", response_model=List[StudyNoteResponse], tags=["Notes"])
async def get_video_notes(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve notes for a specific video belonging to the user."""
    # Verify ownership
    video = get_user_video_or_404(video_id, current_user, db)
    return (
        db.query(StudyNote)
        .filter(StudyNote.video_id == video.id)
        .all()
    )


def _export_video_notes(
    video_id: int,
    file_format: str,
    current_user: User,
    db: Session,
) -> StreamingResponse:
    video = get_user_video_or_404(video_id, current_user, db)
    notes = (
        db.query(StudyNote)
        .filter(StudyNote.video_id == video.id)
        .order_by(StudyNote.id.asc())
        .all()
    )
    if not notes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No study notes are available to export.",
        )

    frame_ids = {note.frame_id for note in notes if note.frame_id is not None}
    frames = (
        db.query(VideoFrame)
        .filter(VideoFrame.id.in_(frame_ids), VideoFrame.video_id == video.id)
        .all()
        if frame_ids
        else []
    )
    frame_paths = {frame.id: frame.file_path for frame in frames}

    if file_format == "pdf":
        payload = build_pdf(video.title, notes, frame_paths)
        media_type = "application/pdf"
    else:
        payload = build_docx(video.title, notes, frame_paths)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    filename = safe_filename(video.title, file_format)
    return StreamingResponse(
        BytesIO(payload),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/videos/{video_id}/notes/export/pdf", tags=["Notes"])
async def export_video_notes_pdf(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _export_video_notes(video_id, "pdf", current_user, db)


@router.get("/videos/{video_id}/notes/export/docx", tags=["Notes"])
async def export_video_notes_docx(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _export_video_notes(video_id, "docx", current_user, db)


@router.post("/videos/{video_id}/notes/generate", response_model=List[StudyNoteResponse], tags=["Notes"])
async def generate_video_notes(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate structured study notes from video transcripts and frames."""
    video = get_user_video_or_404(video_id, current_user, db)

    # Fetch transcripts
    transcripts = (
        db.query(Transcript)
        .filter(Transcript.video_id == video.id)
        .order_by(Transcript.start_time.asc())
        .all()
    )
    if not transcripts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot generate study notes: video has no transcripts yet."
        )

    # Fetch frames
    frames = (
        db.query(VideoFrame)
        .filter(VideoFrame.video_id == video.id)
        .order_by(VideoFrame.timestamp.asc())
        .all()
    )
    transcript_dicts = [
        {
            "start_time": t.start_time,
            "end_time": t.end_time,
            "text": t.text
        }
        for t in transcripts
    ]
    frame_dicts = [
        {
            "id": f.id,
            "timestamp": f.timestamp,
            "timestamp_formatted": f.timestamp_formatted,
            "visual_description": f.visual_description,
            "ocr_text": f.ocr_text,
            "file_path": f.file_path,
        }
        for f in frames
    ]
    frame_dicts = select_educational_frames(frame_dicts)

    with cloud_ai_service.study_notes_generation_lock(video.id):
        # Generate notes via AI service
        try:
            generated_notes = cloud_ai_service.generate_study_notes(
                transcripts=transcript_dicts,
                video_title=video.title,
                frames=frame_dicts,
                video_id=video.id,
            )
        except GroqAPIError as error:
            _raise_groq_http_error(error)

        if not generated_notes:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Study notes could not be generated from the available lecture content.",
            )

        # Clear previous notes for this video to refresh
        db.query(StudyNote).filter(StudyNote.video_id == video.id).delete()

        created_notes = []
        valid_frame_ids = {frame.id for frame in frames}
        for item in generated_notes:
            frame_id = item.get("frame_id")
            if frame_id not in valid_frame_ids:
                frame_id = None
            if item.get("section_key") == "diagrams" and frame_id is None:
                continue
            note_obj = StudyNote(
                video_id=video.id,
                title=item.get("title", "Study Note"),
                description=item.get("description", ""),
                timestamp=item.get("timestamp", ""),
                section_key=item.get("section_key"),
                code_snippet=item.get("code_snippet"),
                code_explanation=item.get("code_explanation"),
                frame_id=frame_id,
                frame_image_url=item.get("frame_image_url"),
                items_json=json.dumps(item.get("items", [])) if item.get("items") else None
            )
            db.add(note_obj)
            created_notes.append(note_obj)

        if not created_notes:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Study notes could not be generated from the available lecture content.",
            )
        db.commit()
        for n in created_notes:
            db.refresh(n)

        return created_notes


# ─── Video Quizzes ────────────────────────────────────────
@router.get("/videos/{video_id}/quizzes", response_model=List[QuizResponse], tags=["Quizzes"])
async def get_video_quizzes(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve quizzes for a specific video belonging to the user."""
    video = get_user_video_or_404(video_id, current_user, db)
    return (
        db.query(Quiz)
        .filter(Quiz.video_id == video.id)
        .all()
    )


@router.post("/videos/{video_id}/quizzes/generate", response_model=List[QuizResponse], tags=["Quizzes"])
async def generate_video_quizzes(
    video_id: int,
    num_questions: int = 5,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate multiple-choice quiz questions for a video."""
    video = get_user_video_or_404(video_id, current_user, db)

    transcripts = (
        db.query(Transcript)
        .filter(Transcript.video_id == video.id)
        .order_by(Transcript.start_time.asc())
        .all()
    )
    if not transcripts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot generate quizzes: video has no transcripts yet."
        )

    frames = (
        db.query(VideoFrame)
        .filter(VideoFrame.video_id == video.id)
        .order_by(VideoFrame.timestamp.asc())
        .all()
    )
    transcript_dicts = [
        {
            "start_time": t.start_time,
            "end_time": t.end_time,
            "text": t.text
        }
        for t in transcripts
    ]
    frame_dicts = [
        {
            "id": f.id,
            "timestamp": f.timestamp,
            "timestamp_formatted": f.timestamp_formatted,
            "visual_description": f.visual_description,
            "ocr_text": f.ocr_text,
        }
        for f in frames
    ]

    try:
        generated_quiz_items = cloud_ai_service.generate_quiz(
            transcripts=transcript_dicts,
            video_title=video.title,
            num_questions=num_questions,
            frames=frame_dicts
        )
    except GroqAPIError as error:
        _raise_groq_http_error(error)

    # Replace existing quizzes with newly generated questions
    db.query(Quiz).filter(Quiz.video_id == video.id).delete()

    created_quizzes = []
    for item in generated_quiz_items:
        opts = item.get("options", [])
        opts_str = json.dumps(opts) if isinstance(opts, (list, dict)) else str(opts)

        quiz_obj = Quiz(
            video_id=video.id,
            question=item.get("question", ""),
            options=opts_str,
            correct_answer=str(item.get("correct_answer", "A")),
            explanation=item.get("explanation"),
            source_transcript=item.get("source_transcript"),
            timestamp=item.get("timestamp"),
            question_type=item.get("question_type")
        )
        db.add(quiz_obj)
        created_quizzes.append(quiz_obj)

    db.commit()
    for q in created_quizzes:
        db.refresh(q)

    return created_quizzes


@router.post("/videos/{video_id}/quizzes/submit", response_model=QuizSubmissionResponse, tags=["Quizzes"])
async def submit_video_quizzes(
    video_id: int,
    submission: QuizSubmissionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Evaluate submitted quiz answers against database answers."""
    video = get_user_video_or_404(video_id, current_user, db)

    # Map answers from list or dict format
    answer_map: Dict[int, str] = {}
    if isinstance(submission.answers, list):
        for item in submission.answers:
            answer_map[item.quiz_id] = item.selected_option.strip().upper()
    elif isinstance(submission.answers, dict):
        for k, v in submission.answers.items():
            try:
                answer_map[int(k)] = str(v).strip().upper()
            except ValueError:
                pass

    quizzes = db.query(Quiz).filter(Quiz.video_id == video.id).all()
    if not quizzes:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No quizzes found for this video")

    results = []
    correct_count = 0

    for q in quizzes:
        user_choice = answer_map.get(q.id)
        is_correct = bool(user_choice and user_choice == q.correct_answer.strip().upper())
        if is_correct:
            correct_count += 1

        results.append(
            QuizEvaluationResult(
                quiz_id=q.id,
                question=q.question,
                selected_option=user_choice,
                correct_answer=q.correct_answer.strip().upper(),
                is_correct=is_correct,
                explanation=q.explanation
            )
        )

    total = len(quizzes)
    score_pct = round((correct_count / total * 100.0), 2) if total > 0 else 0.0

    return QuizSubmissionResponse(
        score=correct_count,
        total=total,
        percentage=score_pct,
        results=results
    )

# ─── Conversation Detail ────────────────────────────────────────
@router.get("/conversations/{conversation_id}", response_model=ConversationResponse, tags=["Conversations"])
async def get_conversation_detail(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve a single conversation belonging to the user."""
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conv


@router.delete("/conversations/{conversation_id}", tags=["Conversations"])
async def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a conversation and its messages belonging to the authenticated user."""
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    db.query(Message).filter(Message.conversation_id == conversation_id).delete(synchronize_session=False)
    db.delete(conv)
    db.commit()
    return {"detail": "Conversation deleted", "id": conversation_id}


@router.post("/chat", response_model=ChatResponse, tags=["RAG Chat"])
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Handle chat queries respecting user preferences.

    Steps:
    1. Verify video ownership.
    2. Retrieve relevant transcript chunks.
    3. Optionally retrieve visual evidence (first matching frame).
    4. Call cloud AI service to generate answer with preferences.
    5. Persist conversation/message.
    6. Build and return ChatResponse respecting toggles.
    """
    logger.info(
        "Chat request received request_video_id=%s conversation_id=%s",
        request.video_id,
        request.conversation_id if request.conversation_id is not None else "none",
    )
    # 1. Verify the explicitly selected video belongs to the user.
    video = get_user_video_or_404(request.video_id, current_user, db)
    logger.info(
        "Chat video resolved request_video_id=%s resolved_video_id=%s",
        request.video_id,
        video.id,
    )
    saved_preferences = {}
    if current_user.preferences:
        try:
            saved_preferences = json.loads(current_user.preferences)
        except Exception:
            saved_preferences = {}

    effective_answer_style = request.answer_style or saved_preferences.get("answerStyle") or "academic"
    effective_answer_length = request.answer_length or saved_preferences.get("answerLength") or "medium"
    effective_show_timestamps = (
        request.show_timestamps
        if request.show_timestamps is not None
        else saved_preferences.get("showTimestamps", True)
    )
    effective_show_transcript = (
        request.show_transcript_evidence
        if request.show_transcript_evidence is not None
        else saved_preferences.get("showTranscriptEvidence", True)
    )
    effective_show_visual = (
        request.show_visual_evidence
        if request.show_visual_evidence is not None
        else saved_preferences.get("showVisualEvidence", True)
    )
    effective_language = request.language or saved_preferences.get("language") or "automatic"
    effective_response_format = request.response_format or saved_preferences.get("responseFormat") or "paragraphs"
    effective_learning_mode = request.learning_mode or saved_preferences.get("learningMode") or "study"
    effective_include_examples = (
        request.include_examples
        if request.include_examples is not None
        else saved_preferences.get("includeExamples", True)
    )
    effective_include_code = (
        request.include_code_examples
        if request.include_code_examples is not None
        else saved_preferences.get("includeCodeExamples", False)
    )
    effective_explain_terms = (
        request.explain_technical_terms
        if request.explain_technical_terms is not None
        else saved_preferences.get("explainTechnicalTerms", True)
    )
    transcript_status = getattr(video, "transcript_status", "ready")
    if transcript_status in ("pending", "processing"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Transcript is still being processed. Please try again in a moment.",
        )
    if transcript_status == "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=getattr(video, "transcript_error", None)
            or "Transcript processing failed for this video.",
        )

    # Load context only from this user's conversation for the selected video.
    conv = None
    conversation_history: List[Dict[str, str]] = []
    if request.conversation_id is not None:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == request.conversation_id, Conversation.user_id == current_user.id)
            .first()
        )
        if conv and conv.video_id == video.id:
            conversation_history = _load_recent_conversation_context(db, conv.id)
            logger.info(
                "Chat conversation context loaded conversation_id=%s video_id=%s messages=%s",
                conv.id,
                video.id,
                len(conversation_history),
            )
        elif conv:
            logger.warning(
                "Chat conversation video mismatch conversation_id=%s "
                "conversation_video_id=%s selected_video_id=%s; starting a new conversation",
                conv.id,
                conv.video_id,
                video.id,
            )
            conv = None
        else:
            logger.info(
                "Chat conversation unavailable conversation_id=%s selected_video_id=%s; "
                "starting a new conversation",
                request.conversation_id,
                video.id,
            )

    if _is_quiz_generation_request(request.question):
        stage = "quiz generation"
        try:
            quiz_items = await generate_video_quizzes(
                video_id=request.video_id,
                current_user=current_user,
                db=db,
            )
        except HTTPException:
            raise
        except Exception as error:
            _log_chat_failure(stage, error)
            raise

        answer = _format_quiz_questions_for_chat(quiz_items)
        questions_generated = answer is not None
        if not questions_generated:
            answer = (
                "I couldn't generate valid practice questions from this video. "
                "Please try again after checking that the lecture transcript is ready."
            )
        ai_result = {
            "found_in_lecture": questions_generated,
            "answer": answer,
            "explanation": "Questions generated from the selected lecture.",
        }
        include_ts = effective_show_timestamps
        include_transcript_evidence = effective_show_transcript
        conv, assistant_msg = _persist_chat_exchange(
            db=db,
            conversation=conv,
            current_user=current_user,
            video_id=request.video_id,
            video_title=video.title,
            question=request.question,
            ai_result=ai_result,
            include_timestamps=include_ts,
            include_transcript_evidence=include_transcript_evidence,
        )
        return ChatResponse(
            answer=answer,
            explanation=ai_result["explanation"],
            evidence="",
            timestamp="",
            video_title=video.title,
            sources=[],
            found_in_lecture=ai_result["found_in_lecture"],
            conversation_id=conv.id,
            message_id=assistant_msg.id,
        )

    stage = "question interpretation"
    try:
        question_interpretation = cloud_ai_service.interpret_question(
            question=request.question,
            conversation_history=conversation_history,
            video_title=video.title,
        )
        retrieval_question = question_interpretation.standalone_question
        logger.info(
            "Chat stage=question_interpretation video_id=%s interpreted_question=%s "
            "query_variants=%s question_parts=%s fallback_used=%s fallback_reason=%s "
            "standalone_matches_original=%s",
            request.video_id,
            _safe_question_for_log(retrieval_question),
            len(question_interpretation.search_queries),
            len(question_interpretation.question_parts),
            question_interpretation.fallback_used,
            question_interpretation.fallback_reason or "none",
            retrieval_question.strip().casefold() == request.question.strip().casefold(),
        )

        # 2. Retrieve relevant chunks across the interpreted search facets.
        stage = "transcript retrieval"
        top_k = min(5, max(3, request.top_k or 3))
        chunks = rag_service.retrieve_question_chunks(
            video_id=request.video_id,
            question=request.question,
            retrieval_question=retrieval_question,
            top_k=top_k,
            db=db,
            search_queries=question_interpretation.search_queries,
            preserve_chronology=question_interpretation.chronological,
        )
        logger.info(
            "Chat stage=transcript_retrieval video_id=%s query_variants=%s "
            "retrieved_chunks=%s",
            request.video_id,
            len(question_interpretation.search_queries),
            len(chunks),
        )

        # 3. Retrieve visual evidence only for questions that refer to visual content.
        stage = "visual evidence retrieval"
        visual_evidence = None
        if effective_show_visual and question_requests_visual_evidence(
            request.question,
            retrieval_question,
            *question_interpretation.question_parts,
        ):
            visual_matches = rag_service.retrieve_relevant_frames(
                video_id=request.video_id,
                query=retrieval_question,
                top_k=1,
                db=db,
                threshold=0.50,
            )
            visual_evidence = visual_matches[0] if visual_matches else None
        else:
            logger.info(
                "Chat stage=visual_evidence_retrieval video_id=%s retrieved_frames=0 "
                "reason=not_requested_or_not_visual_question",
                video.id,
            )

        mismatched_transcript_video_evidence = sum(
            chunk.get("video_id") != request.video_id
            for chunk in chunks
        )
        visual_video_matches = (
            not visual_evidence
            or visual_evidence.get("video_id") == request.video_id
        )
        evidence_belongs_to_selected_video = (
            bool(chunks or visual_evidence)
            and mismatched_transcript_video_evidence == 0
            and visual_video_matches
        )
        logger.info(
            "Chat stage=evidence_selection video_id=%s evidence_empty=%s "
            "transcript_chunks=%s visual_evidence=%s mismatched_video_chunks=%s "
            "visual_video_matches=%s all_evidence_matches_selected_video=%s",
            request.video_id,
            not chunks and not visual_evidence,
            len(chunks),
            bool(visual_evidence),
            mismatched_transcript_video_evidence,
            visual_video_matches,
            evidence_belongs_to_selected_video,
        )

        # 4. Call AI service
        stage = "RAG answer generation"
        ai_result = cloud_ai_service.generate_rag_answer(
            question=request.question,
            video_title=video.title,
            evidence_chunks=chunks,
            visual_evidence=visual_evidence,
            answer_style=effective_answer_style,
            answer_length=effective_answer_length,
            show_timestamps=effective_show_timestamps,
            show_transcript_evidence=effective_show_transcript,
            retrieval_question=retrieval_question,
            conversation_history=conversation_history,
            question_parts=question_interpretation.question_parts,
            video_id=video.id,
            language=effective_language,
            response_format=effective_response_format,
            learning_mode=effective_learning_mode,
            include_examples=effective_include_examples,
            include_code_examples=effective_include_code,
            explain_technical_terms=effective_explain_terms,
        )
    except GroqAPIError as error:
        _log_chat_failure(stage, error, video_id=request.video_id)
        http_status = error.status_code if error.status_code in (429, 503) else 502
        raise HTTPException(status_code=http_status, detail=str(error)) from error
    except Exception as error:
        _log_chat_failure(stage, error, video_id=request.video_id)
        raise
    found = ai_result.get("found_in_lecture", True)
    fallback_reason = (
        _safe_question_for_log(str(ai_result.get("explanation") or "unspecified"))
        if not found
        else "none"
    )
    logger.info(
        "Chat pipeline final video_id=%s retrieved_chunks=%s visual_evidence=%s "
        "found_in_lecture=%s http_status=200 outcome=%s fallback_reason=%s",
        request.video_id,
        len(chunks),
        bool(visual_evidence),
        found,
        "grounded_answer" if found else "evidence_or_grounding_rejected",
        fallback_reason,
    )
    include_ts = request.show_timestamps if request.show_timestamps is not None else True
    include_transcript_evidence = (
        request.show_transcript_evidence
        if request.show_transcript_evidence is not None
        else True
    )

    # 5. Persist conversation/message
    conv, assistant_msg = _persist_chat_exchange(
        db=db,
        conversation=conv,
        current_user=current_user,
        video_id=request.video_id,
        video_title=video.title,
        question=request.question,
        ai_result=ai_result,
        include_timestamps=include_ts,
        include_transcript_evidence=include_transcript_evidence,
    )

    # 6. Build response model
    primary_chunk = chunks[0] if chunks else None
    primary_start_time = ai_result.get("primary_start_time")
    primary_end_time = ai_result.get("primary_end_time")
    if primary_start_time is None and chunks:
        primary_evidence = ai_result.get("primary_evidence", "")
        cited_chunk = next(
            (
                chunk
                for chunk in chunks
                if primary_evidence
                and primary_evidence in str(chunk.get("text", ""))
            ),
            primary_chunk if not ai_result.get("primary_timestamp") else None,
        )
        if cited_chunk:
            primary_start_time = cited_chunk["start_time"]
            primary_end_time = cited_chunk["end_time"]
    evidence_sources = ai_result.get("evidence_sources")
    if not isinstance(evidence_sources, list):
        evidence_sources = chunks
    visual_evidence_verified = ai_result.get("visual_evidence_verified")
    if visual_evidence_verified is None:
        visual_evidence_verified = bool(ai_result.get("visual_explanation"))

    response = ChatResponse(
        answer=ai_result.get("answer", ""),
        explanation=ai_result.get("explanation", ""),
        evidence=ai_result.get("primary_evidence", "")
        if include_transcript_evidence and found
        else "",
        timestamp=ai_result.get("primary_timestamp", "") if include_ts and found else "",
        start_time=primary_start_time if (found and include_ts) else None,
        end_time=primary_end_time if (found and include_ts) else None,
        video_title=video.title,
        sources=[
            ChatSourceResponse(
                source_id=ch.get("source_id"),
                chunk_id=ch["chunk_id"],
                video_id=ch.get("video_id") or request.video_id,
                video_title=video.title,
                start_time=ch["start_time"],
                end_time=ch.get("end_time", ch["start_time"]),
                timestamp=ch.get("timestamp", ch.get("timestamp_formatted", "")),
                text=ch["text"],
                relevance_score=ch.get("relevance_score"),
            )
            for ch in (evidence_sources if found else [])
        ],
        found_in_lecture=ai_result.get("found_in_lecture", True),
        conversation_id=conv.id,
        message_id=assistant_msg.id,
        visual_evidence=VisualEvidenceResponse(
            frame_id=visual_evidence["frame_id"],
            frame_index=visual_evidence["frame_index"],
            video_id=request.video_id,
            timestamp=visual_evidence["timestamp"],
            timestamp_formatted=visual_evidence["timestamp_formatted"],
            image_url=visual_evidence["image_url"],
            visual_description=ai_result.get("visual_explanation")
            or visual_evidence["visual_description"],
            ocr_text=visual_evidence.get("ocr_text"),
            relevance_score=None,
        )
        if visual_evidence
        and effective_show_visual
        and visual_evidence_verified
        else None,
    )
    return response


@router.get(
    "/videos/{video_id}/chunks",
    response_model=List[TranscriptChunkResponse],
    tags=["Transcripts"],
)
async def get_video_chunks(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve indexed transcript chunks for a video belonging to the user."""
    video = get_user_video_or_404(video_id, current_user, db)
    chunks = (
        db.query(TranscriptChunk)
        .filter(TranscriptChunk.video_id == video.id)
        .order_by(TranscriptChunk.chunk_index.asc())
        .all()
    )
    return chunks
