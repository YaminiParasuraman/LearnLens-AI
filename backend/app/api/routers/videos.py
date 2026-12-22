import logging
from fastapi import APIRouter
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from fastapi import Depends, HTTPException, UploadFile, File, Form, status
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user, get_media_user
from app.core.config import settings
from app.models.models import Video, Transcript, Conversation, Message, StudyNote, Quiz, VideoFrame, TranscriptChunk, ProcessingJob, User
from app.schemas.schemas import VideoResponse, VideoDetailResponse, VideoFrameResponse
from app.utils.ffmpeg import format_seconds
from app.utils.frame_paths import resolve_frame_image_path
from app.services.video_processor import video_processor
from app.services.rag_service import rag_service
from app.services.ocr_service import ocr_service
from app.api.ownership import get_user_video_or_404

router = APIRouter()
logger = logging.getLogger("app.api.endpoints")

@router.get("/videos/{video_id}/frames/{frame_id}/image", tags=["Frames"])  # type: ignore[arg-type]
async def get_frame_image(
    video_id: int,
    frame_id: int,
    current_user: User = Depends(get_media_user),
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
        from fastapi.responses import RedirectResponse
        from app.services.supabase_storage import supabase_storage

        if supabase_storage.is_configured and frame.file_path:
            signed_url = supabase_storage.create_signed_url(frame.file_path, expires_in=3600)
            if signed_url:
                return RedirectResponse(url=signed_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
        logger.warning(
            "Frame image file missing video_id=%s frame_id=%s stored_path_is_set=%s",
            video.id,
            frame.id,
            bool(frame.file_path),
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image file not found")
    return FileResponse(str(image_path), media_type="image/jpeg")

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

    from app.services.supabase_storage import supabase_storage

    stored_file_path = str(dest)
    if supabase_storage.is_configured:
        object_key = f"uploads/{dest.name}"
        supabase_storage.upload_file(dest, object_key, content_type=file.content_type or "video/mp4")
        stored_file_path = object_key
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass

    video = Video(
        owner_user_id=current_user.id,
        title=title,
        filename=safe_name,
        file_path=stored_file_path,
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

@router.delete("/videos/{video_id}", tags=["Videos"])
async def delete_video(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a video and all its associated data (transcripts, notes, quizzes, frames, conversations, chunks, jobs)."""
    video = get_user_video_or_404(video_id, current_user, db)

    from app.services.supabase_storage import supabase_storage
    if supabase_storage.is_configured:
        frame_rows = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).all()
        for fr in frame_rows:
            if fr.file_path and not Path(fr.file_path).is_file():
                supabase_storage.delete_file(fr.file_path)
        if video.file_path and not Path(video.file_path).is_file() and not video.file_path.startswith(("http://", "https://")):
            supabase_storage.delete_file(video.file_path)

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

@router.post("/videos/{video_id}/media-token", tags=["Videos"])
async def issue_media_token(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Issue a short-lived (5 min), video-scoped token for HTML5 video/img media URLs."""
    from app.core.security import create_media_token

    get_user_video_or_404(video_id, current_user, db)
    return {
        "media_token": create_media_token(current_user.id, video_id, expires_delta_seconds=300),
        "expires_in": 300,
    }

@router.get("/videos/{video_id}/stream", tags=["Videos"])
async def stream_video(
    video_id: int,
    current_user: User = Depends(get_media_user),
    db: Session = Depends(get_db),
):
    """Stream a video file for playback. Supports range requests for seeking."""
    video = get_user_video_or_404(video_id, current_user, db)

    video_path = Path(video.file_path)
    if not video_path.is_file():
        from fastapi.responses import RedirectResponse
        from app.services.supabase_storage import supabase_storage

        if supabase_storage.is_configured:
            signed_url = supabase_storage.create_signed_url(video.file_path, expires_in=3600)
            if signed_url:
                return RedirectResponse(url=signed_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video file not found.")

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

def _resolve_frame_image_path(frame: VideoFrame, video: Video) -> Optional[Path]:
    return resolve_frame_image_path(
        frame.file_path,
        frame.filename,
        video.id,
        video.owner_user_id,
    )
