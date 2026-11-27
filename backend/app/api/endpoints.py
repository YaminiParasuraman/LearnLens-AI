import os
import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, BackgroundTasks
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.core.config import settings
from app.models.models import Video, Transcript, Conversation, Message, StudyNote, Quiz, VideoFrame, TranscriptChunk, User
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
    ChatResponse
)
from app.utils.ffmpeg import get_video_duration, format_seconds
from app.services.video_processor import video_processor
from app.services.rag_service import rag_service
from app.services.ai_service import cloud_ai_service
from app.services.ocr_service import ocr_service

router = APIRouter()


def get_user_video_or_404(video_id: int, user: User, db: Session) -> Video:
    """Helper to verify that a video exists and belongs to the authenticated user."""
    video = db.query(Video).filter(Video.id == video_id).first()
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with id {video_id} not found."
        )
    if video.owner_user_id is not None and video.owner_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this video."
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
        storage_path=str(settings.upload_path)
    )


@router.get("/videos", response_model=List[VideoResponse], tags=["Videos"])
async def list_videos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve all videos owned by the authenticated user, ordered by most recent."""
    videos = db.query(Video).filter(
        Video.owner_user_id == current_user.id
    ).order_by(Video.created_at.desc()).all()
    return videos


@router.get("/videos/{video_id}", response_model=VideoDetailResponse, tags=["Videos"])
async def get_video_detail(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve a single video with all transcripts, notes, quizzes, and extracted frames after verifying ownership."""
    video = get_user_video_or_404(video_id, current_user, db)
    return video


@router.delete("/videos/{video_id}", tags=["Videos"])
async def delete_video(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a video and all associated data after verifying ownership."""
    video = get_user_video_or_404(video_id, current_user, db)
    
    # Clean up physical files if they exist
    try:
        if video.file_path and Path(video.file_path).exists() and not video.source_url:
            Path(video.file_path).unlink(missing_ok=True)
        # Clean up frames folder
        user_frames_dir = settings.frames_path / str(current_user.id) / str(video_id)
        if user_frames_dir.exists():
            import shutil
            shutil.rmtree(user_frames_dir, ignore_errors=True)
        legacy_frames_dir = settings.frames_path / str(video_id)
        if legacy_frames_dir.exists():
            import shutil
            shutil.rmtree(legacy_frames_dir, ignore_errors=True)
    except Exception as e:
        logger.warning(f"Error deleting physical files for video {video_id}: {e}")

    db.delete(video)
    db.commit()
    return {"message": f"Video {video_id} ('{video.title}') deleted successfully."}


@router.get("/videos/{video_id}/status", tags=["Videos"])
async def get_video_status(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve current processing status for an owned video."""
    video = get_user_video_or_404(video_id, current_user, db)
    frames_count = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).count()
    ocr_frames_count = db.query(VideoFrame).filter(
        VideoFrame.video_id == video_id,
        VideoFrame.ocr_text.isnot(None),
        VideoFrame.ocr_text != ""
    ).count()
    from datetime import datetime, timezone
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

    job_status = job.status if job else (
        "queued" if video.status == "Uploaded"
        else "processing" if video.status == "Processing"
        else "completed" if video.status == "Completed"
        else "failed"
    )

    if job_status in ("completed", "failed", "cancelled") and job and job.elapsed_seconds is not None:
        elapsed = max(0, int(job.elapsed_seconds))
    elif job_status == "processing":
        elapsed = max(0, int((now_utc - started_at).total_seconds()))
    else:
        elapsed = 0

    last_hb = job.last_heartbeat_at.replace(tzinfo=timezone.utc) if (job and job.last_heartbeat_at) else started_at
    seconds_since_hb = max(0, int((now_utc - last_hb).total_seconds()))
    is_stuck = (job_status == "processing") and (seconds_since_hb > 180)

    current_stage = (
        job.current_stage if (job and job.current_stage)
        else "Queued for processing" if video.status == "Uploaded"
        else "Extracting audio" if video.status == "Processing"
        else "Processing completed" if video.status == "Completed"
        else "Processing failed"
    )

    return {
        "job_id": job.id if job else None,
        "video_id": video.id,
        "title": video.title,
        "status": video.status,
        "job_status": job_status,
        "frames_extracted": frames_count,
        "ocr_frames_detected": ocr_frames_count,
        "ocr_status": "Completed" if video.status == "Completed" else ("Processing" if video.status == "Processing" else "Pending"),
        "duration": video.duration,
        "error_message": (job.error_message if job and job.error_message else video.error_message),
        "processing_started_at": started_at.isoformat(),
        "processing_ended_at": job.ended_at.replace(tzinfo=timezone.utc).isoformat() if (job and job.ended_at) else None,
        "elapsed_seconds": elapsed,
        "current_stage": current_stage,
        "is_stuck": is_stuck
    }


@router.post("/videos/{video_id}/retry", tags=["Videos"])
async def retry_video_processing(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retry processing for a failed or stuck video without creating a duplicate record."""
    video = get_user_video_or_404(video_id, current_user, db)
    if video.status == "Completed":
        return {"video_id": video.id, "status": video.status, "message": "Video is already completed."}
    video.status = "Uploaded"
    video.error_message = None
    db.commit()
    video_processor.process_video_task(video.id)
    return {"video_id": video.id, "status": video.status, "message": "Retry scheduled."}


@router.post(
    "/videos/upload",
    response_model=VideoResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Videos"]
)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Upload a video file with strict validation and chunked streaming to user-isolated directory:
    1. Validates file extension (.mp4, .mov, .webm).
    2. Streams to disk in 1 MB chunks without loading the entire video into RAM.
    3. Saves into user-isolated folder (uploads/{user_id}/).
    4. Associates video with current_user.id (server-side only).
    5. Enqueues background FFmpeg processing.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided in upload request."
        )

    # 1. Validate File Extension
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type '{file_ext}'. Allowed formats: {', '.join(settings.ALLOWED_EXTENSIONS)}"
        )

    # 2. Validate MIME Type
    content_type = file.content_type or ""
    valid_mime_prefixes = ("video/", "application/octet-stream")
    if not any(content_type.startswith(prefix) for prefix in valid_mime_prefixes):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid MIME type '{content_type}'. Must be a video file."
        )

    # Prepare secure user-isolated destination: data/uploads/{user_id}/
    user_upload_dir = settings.upload_path / str(current_user.id)
    user_upload_dir.mkdir(parents=True, exist_ok=True)

    safe_filename = Path(file.filename).name
    destination_path = user_upload_dir / safe_filename
    
    # Avoid accidental overwriting by appending timestamp if filename exists
    if destination_path.exists():
        stem = destination_path.stem
        destination_path = user_upload_dir / f"{stem}_{int(datetime.utcnow().timestamp())}{file_ext}"

    total_bytes_written = 0
    chunk_size = 1024 * 1024  # 1 MB chunk buffer

    try:
        with open(destination_path, "wb") as out_file:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                total_bytes_written += len(chunk)
                if total_bytes_written > settings.max_upload_bytes:
                    out_file.close()
                    if destination_path.exists():
                        destination_path.unlink()
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds maximum upload size of {settings.MAX_UPLOAD_SIZE_MB} MB."
                    )
                out_file.write(chunk)
    except HTTPException:
        raise
    except Exception as e:
        if destination_path.exists():
            destination_path.unlink()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error saving video file: {str(e)}"
        )
    finally:
        await file.close()

    duration = get_video_duration(destination_path)

    # Save video with owner_user_id strictly from authenticated session
    video_record = Video(
        owner_user_id=current_user.id,
        title=Path(file.filename).stem.replace("_", " ").title(),
        filename=destination_path.name,
        file_path=str(destination_path.resolve()),
        file_size=total_bytes_written,
        mime_type=content_type or "video/mp4",
        duration=duration,
        status="Uploaded"
    )
    db.add(video_record)
    db.commit()
    db.refresh(video_record)

    background_tasks.add_task(video_processor.process_video_task, video_record.id)
    return video_record


@router.post(
    "/videos/youtube",
    response_model=VideoResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Videos"]
)
async def add_youtube_video(
    request: YouTubeVideoRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Accept a YouTube or online video URL:
    1. Validates YouTube URL structure and extracts 11-char video ID.
    2. Checks for duplicates for this specific user.
    3. Fetches real video title and duration.
    4. Sets initial status to 'Uploaded' / 'Pending' linked to current_user.id.
    5. Enqueues sequential background task to extract captions/audio transcripts.
    """
    from app.services.youtube_service import extract_youtube_video_id, fetch_youtube_metadata

    url = request.url.strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid URL. Must begin with http:// or https://"
        )

    yt_id = extract_youtube_video_id(url)
    if not yt_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid YouTube URL. Please provide a standard YouTube video link (e.g. https://www.youtube.com/watch?v=... or https://youtu.be/...)."
        )

    # 1. Check for duplicates for THIS user
    canonical_url = f"https://www.youtube.com/watch?v={yt_id}"
    existing_video = db.query(Video).filter(
        Video.owner_user_id == current_user.id,
        (
            (Video.source_url == url) |
            (Video.source_url == canonical_url) |
            (Video.file_path == url) |
            (Video.file_path == canonical_url)
        )
    ).first()

    if existing_video:
        # If it failed previously, allow retry by enqueuing again
        if existing_video.status == "Failed":
            existing_video.status = "Uploaded"
            existing_video.error_message = None
            db.commit()
            background_tasks.add_task(
                video_processor.process_video_task,
                existing_video.id,
                request.frame_interval or settings.FRAME_INTERVAL_SECONDS
            )
        return existing_video

    # 2. Set initial title immediately (metadata & duration are fetched in background)
    title = request.title.strip() if request.title else f"YouTube Lecture ({yt_id})"
    duration = 0.0

    # 3. Save Video Record in SQLite with owner_user_id
    video_record = Video(
        owner_user_id=current_user.id,
        title=title,
        filename=f"youtube_{yt_id}.mp4",
        file_path=canonical_url,
        file_size=0,
        mime_type="video/youtube",
        duration=duration,
        status="Uploaded",
        source_url=canonical_url
    )
    db.add(video_record)
    db.commit()
    db.refresh(video_record)

    # 4. Enqueue background transcript and frame extraction with configurable interval
    background_tasks.add_task(
        video_processor.process_video_task,
        video_record.id,
        request.frame_interval or settings.FRAME_INTERVAL_SECONDS
    )

    return video_record


@router.get("/videos/{video_id}/frames", response_model=List[VideoFrameResponse], tags=["Videos"])
async def get_video_frames(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve all extracted frames for a video with timestamps after verifying ownership."""
    get_user_video_or_404(video_id, current_user, db)
    frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.timestamp.asc()).all()
    results = []
    for f in frames:
        results.append(VideoFrameResponse(
            id=f.id,
            video_id=f.video_id,
            frame_index=f.frame_index,
            timestamp=f.timestamp,
            timestamp_formatted=f.timestamp_formatted,
            filename=f.filename,
            image_url=f"/api/videos/{video_id}/frames/{f.id}/image",
            ocr_text=f.ocr_text,
            visual_description=f.visual_description
        ))
    return results


@router.post("/videos/{video_id}/frames/index", tags=["Videos"])
def index_frames_endpoint(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Generate visual descriptions and vector embeddings for video frames after verifying ownership."""
    video = get_user_video_or_404(video_id, current_user, db)
    frames = rag_service.index_video_frames(video_id, db)
    return {
        "video_id": video_id,
        "frames_indexed": len(frames),
        "message": f"Successfully indexed {len(frames)} visual frames for video '{video.title}'."
    }


@router.post("/videos/{video_id}/frames/ocr", tags=["Videos"])
def run_ocr_on_frames(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Run Tesseract OCR on all extracted frames for a video after verifying ownership.
    """
    video = get_user_video_or_404(video_id, current_user, db)

    if not ocr_service.is_available:
        raise HTTPException(
            status_code=503,
            detail="Tesseract OCR engine is not available. Check tessdata installation."
        )

    frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.frame_index.asc()).all()
    if not frames:
        return {"video_id": video_id, "frames_processed": 0, "ocr_detected_count": 0,
                "message": "No frames found for this video."}

    previous_ocr_text = None
    ocr_detected_count = 0
    frames_processed = 0

    for frame_rec in frames:
        f_path = Path(frame_rec.file_path)
        if not f_path.exists():
            continue
        extracted_text = ocr_service.extract_text_from_frame(f_path)
        if extracted_text and extracted_text == previous_ocr_text:
            frame_rec.ocr_text = None
        else:
            frame_rec.ocr_text = extracted_text
            if extracted_text:
                previous_ocr_text = extracted_text
                ocr_detected_count += 1
        frames_processed += 1

    db.commit()
    return {
        "video_id": video_id,
        "frames_processed": frames_processed,
        "ocr_detected_count": ocr_detected_count,
        "message": f"OCR completed on {frames_processed} frames for '{video.title}'. Text detected on {ocr_detected_count} frames."
    }


@router.get("/videos/{video_id}/frames/{frame_id}/image", tags=["Videos"])
async def get_frame_image(
    video_id: int,
    frame_id: int,
    db: Session = Depends(get_db)
):
    """Serve the JPEG image of an extracted frame."""
    frame = db.query(VideoFrame).filter(VideoFrame.id == frame_id, VideoFrame.video_id == video_id).first()
    if not frame:
        raise HTTPException(status_code=404, detail="Frame not found.")

    target_path = Path(frame.file_path) if frame.file_path else None
    if not target_path or not target_path.exists():
        candidates = [
            settings.BASE_DIR / (frame.file_path or ""),
            settings.frames_path / str(video_id) / frame.filename,
            settings.frames_path / str(video_id) / f"frame_{frame.frame_index:04d}.jpg"
        ]
        found = next((p for p in candidates if p.exists()), None)
        if found:
            target_path = found
        else:
            raise HTTPException(status_code=404, detail="Frame image file not found.")

    return FileResponse(target_path, media_type="image/jpeg")


@router.get("/videos/{video_id}/stream", tags=["Videos"])
async def stream_video(
    video_id: int,
    db: Session = Depends(get_db)
):
    """Stream the uploaded video file for in-browser video playback."""
    video = db.query(Video).filter(Video.id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found.")

    target_path = Path(video.file_path) if video.file_path else None
    if not target_path or not target_path.exists():
        candidates = [
            settings.BASE_DIR / (video.file_path or ""),
            settings.upload_path / video.filename,
            settings.upload_path / Path(video.file_path or "").name
        ]
        found = next((p for p in candidates if p.exists()), None)
        if found:
            target_path = found
        else:
            raise HTTPException(
                status_code=404,
                detail=f"Video file '{video.filename}' not found on server disk."
            )

    return FileResponse(target_path, media_type=video.mime_type or "video/mp4")


def format_quiz_response(q: Quiz) -> QuizResponse:
    opts = q.options
    if isinstance(opts, str):
        try:
            opts = json.loads(opts)
        except Exception:
            pass
    return QuizResponse(
        id=q.id,
        video_id=q.video_id,
        question=q.question,
        options=opts,
        correct_answer=q.correct_answer,
        explanation=q.explanation,
        source_transcript=getattr(q, "source_transcript", None),
        timestamp=getattr(q, "timestamp", None),
        question_type=getattr(q, "question_type", None),
        created_at=q.created_at
    )


@router.get("/notes", response_model=List[StudyNoteResponse], tags=["Study Notes"])
async def list_study_notes(
    video_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve study notes for the authenticated user's videos."""
    query = db.query(StudyNote).join(Video, StudyNote.video_id == Video.id).filter(
        Video.owner_user_id == current_user.id
    )
    if video_id is not None:
        get_user_video_or_404(video_id, current_user, db)
        query = query.filter(StudyNote.video_id == video_id)
    return query.order_by(StudyNote.id.asc()).all()


@router.get("/videos/{video_id}/notes", response_model=List[StudyNoteResponse], tags=["Study Notes"])
def get_video_notes(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve structured study notes for an owned video."""
    get_user_video_or_404(video_id, current_user, db)
    notes = db.query(StudyNote).filter(StudyNote.video_id == video_id).order_by(StudyNote.id.asc()).all()
    return notes


@router.post("/videos/{video_id}/notes/generate", response_model=List[StudyNoteResponse], tags=["Study Notes"])
def generate_video_notes(
    video_id: int,
    force: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate structured, exam-ready educational study notes from the selected video's transcript.
    Returns cached notes immediately if already generated unless force=True.
    """
    video = get_user_video_or_404(video_id, current_user, db)

    if not force:
        existing_notes = db.query(StudyNote).filter(StudyNote.video_id == video_id).order_by(StudyNote.id.asc()).all()
        if existing_notes:
            return [format_note_response(n, db) for n in existing_notes]

    transcripts = db.query(Transcript).filter(Transcript.video_id == video_id).order_by(Transcript.start_time.asc()).all()
    if not transcripts:
        raise HTTPException(status_code=400, detail="No transcripts found for this video. Please ensure the video has transcripts.")

    transcripts_data = [
        {
            "start_time": t.start_time,
            "end_time": t.end_time,
            "text": t.text,
            "segment_id": t.segment_id
        }
        for t in transcripts
    ]

    # Fetch extracted video frames for diagrams & visual references
    frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.frame_index.asc()).all()
    frames_data = [
        {
            "id": f.id,
            "frame_index": f.frame_index,
            "timestamp": f.timestamp,
            "timestamp_formatted": f.timestamp_formatted,
            "filename": f.filename,
            "visual_description": f.visual_description,
            "image_url": f"/api/videos/{video_id}/frames/{f.id}/image"
        }
        for f in frames
    ]

    generated = cloud_ai_service.generate_study_notes(transcripts_data, video.title, frames=frames_data)

    # Clear old notes for this video to store the clean 8-section notes
    db.query(StudyNote).filter(StudyNote.video_id == video_id).delete()
    db.commit()

    saved_notes = []
    for item in generated:
        frame_id = item.get("frame_id")
        frame_url = f"/api/videos/{video_id}/frames/{frame_id}/image" if frame_id else item.get("frame_image_url")
        note = StudyNote(
            video_id=video_id,
            title=item.get("title", "Lecture Note"),
            description=item.get("description", ""),
            timestamp=item.get("timestamp", "00:00"),
            section_key=item.get("section_key"),
            code_snippet=item.get("code_snippet"),
            code_explanation=item.get("code_explanation"),
            frame_id=frame_id,
            frame_image_url=frame_url,
            items_json=json.dumps(item.get("items")) if item.get("items") else None
        )
        db.add(note)
        saved_notes.append(note)
    db.commit()
    for note in saved_notes:
        db.refresh(note)

    return saved_notes


@router.get("/videos/{video_id}/notes/download", tags=["Study Notes"])
def download_video_notes(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Allow students to download structured educational study notes as a formatted markdown document."""
    video = get_user_video_or_404(video_id, current_user, db)

    notes = db.query(StudyNote).filter(StudyNote.video_id == video_id).order_by(StudyNote.id.asc()).all()
    if not notes:
        # Auto-generate if transcripts exist
        transcripts = db.query(Transcript).filter(Transcript.video_id == video_id).order_by(Transcript.start_time.asc()).all()
        if transcripts:
            transcripts_data = [{"start_time": t.start_time, "end_time": t.end_time, "text": t.text} for t in transcripts]
            frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.frame_index.asc()).all()
            frames_data = [{"id": f.id, "timestamp_formatted": f.timestamp_formatted, "visual_description": f.visual_description} for f in frames]
            generated = cloud_ai_service.generate_study_notes(transcripts_data, video.title, frames=frames_data)
            for item in generated:
                frame_id = item.get("frame_id")
                note = StudyNote(
                    video_id=video_id,
                    title=item.get("title", "Lecture Note"),
                    description=item.get("description", ""),
                    timestamp=item.get("timestamp", "00:00"),
                    section_key=item.get("section_key"),
                    code_snippet=item.get("code_snippet"),
                    code_explanation=item.get("code_explanation"),
                    frame_id=frame_id,
                    frame_image_url=f"/api/videos/{video_id}/frames/{frame_id}/image" if frame_id else None
                )
                db.add(note)
            db.commit()
            notes = db.query(StudyNote).filter(StudyNote.video_id == video_id).order_by(StudyNote.id.asc()).all()
        else:
            raise HTTPException(status_code=400, detail="No study notes or transcripts found for this video.")

    dur_str = format_seconds(video.duration or 0)
    safe_slug = re.sub(r'[^a-zA-Z0-9_\-]', '_', video.title)

    lines = [
        f"# Study Notes: {video.title}",
        f"**Source Video Duration:** {dur_str} | **Export Date:** {video.created_at.strftime('%Y-%m-%d') if video.created_at else 'Recent'}",
        "**Educational Grounding:** Generated strictly from lecture transcript and actual video frame slides.",
        "",
        "---",
        "",
        "## Table of Contents",
        "- [A. Introduction](#a-introduction)",
        "- [B. Important Concepts](#b-important-concepts)",
        "- [C. Important Definitions](#c-important-definitions)",
        "- [D. Important Examples](#d-important-examples)",
        "- [E. Important Programs / Code](#e-important-programs--code)",
        "- [F. Important Diagrams](#f-important-diagrams)",
        "- [G. Key Points](#g-key-points)",
        "- [H. Final Summary](#h-final-summary)",
        "",
        "---",
        ""
    ]

    for idx, note in enumerate(notes, start=1):
        lines.append(f"## {note.title}")
        lines.append(f"⏱️ **Source Timestamp:** `[{note.timestamp}]`\n")
        lines.append(note.description)

        # Include Code Block if present
        if note.code_snippet:
            lines.append("\n```python")
            lines.append(note.code_snippet.strip())
            lines.append("```\n")
            if note.code_explanation:
                lines.append("### Code Explanation & Output:")
                lines.append(note.code_explanation)

        # Include Diagram reference if present
        if note.frame_id or note.frame_image_url:
            lines.append(f"\n> 🖼️ **Associated Lecture Diagram:** Frame #{note.frame_id or 'Visual'} at timestamp `[{note.timestamp}]`")

        lines.append("\n---\n")

    md_content = "\n".join(lines)
    return Response(
        content=md_content,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="Study_Notes_{safe_slug}.md"',
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )


@router.get("/conversations", response_model=List[ConversationResponse], tags=["Conversations"])
async def list_conversations(
    video_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve conversations belonging strictly to the authenticated user."""
    from sqlalchemy import or_
    # Match on user_id, or fallback to Video.owner_user_id for backwards compatibility
    query = db.query(Conversation).join(Video, Conversation.video_id == Video.id).filter(
        or_(
            Conversation.user_id == current_user.id,
            (Conversation.user_id.is_(None) & (Video.owner_user_id == current_user.id))
        )
    )
    if video_id is not None:
        get_user_video_or_404(video_id, current_user, db)
        query = query.filter(Conversation.video_id == video_id)
    return query.order_by(Conversation.created_at.desc()).all()


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse, tags=["Conversations"])
async def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve a single conversation after verifying ownership."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    
    # Check user ownership directly or through video ownership
    if conv.user_id is not None and conv.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not have permission to access this conversation.")
    get_user_video_or_404(conv.video_id, current_user, db)
    return conv


@router.delete("/conversations/{conversation_id}", tags=["Conversations"])
async def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a conversation after verifying ownership."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    
    if conv.user_id is not None and conv.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You do not have permission to delete this conversation.")
    get_user_video_or_404(conv.video_id, current_user, db)
    db.delete(conv)
    db.commit()
    return {"message": f"Conversation {conversation_id} deleted successfully."}


@router.get("/quizzes", response_model=List[QuizResponse], tags=["Quizzes"])
async def list_quizzes(
    video_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve all generated quizzes for the authenticated user's videos."""
    query = db.query(Quiz).join(Video, Quiz.video_id == Video.id).filter(
        Video.owner_user_id == current_user.id
    )
    if video_id is not None:
        get_user_video_or_404(video_id, current_user, db)
        query = query.filter(Quiz.video_id == video_id)
    quizzes = query.order_by(Quiz.id.asc()).all()
    return [format_quiz_response(q) for q in quizzes]


@router.get("/videos/{video_id}/quizzes", response_model=List[QuizResponse], tags=["Quizzes"])
def get_video_quizzes(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve all multiple-choice questions for an owned video."""
    get_user_video_or_404(video_id, current_user, db)
    quizzes = db.query(Quiz).filter(Quiz.video_id == video_id).order_by(Quiz.id.asc()).all()
    return [format_quiz_response(q) for q in quizzes]


@router.post("/videos/{video_id}/quizzes/generate", response_model=List[QuizResponse], tags=["Quizzes"])
def generate_video_quizzes(
    video_id: int,
    num_questions: int = 5,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate multiple-choice questions from lecture content for an owned video.
    """
    video = get_user_video_or_404(video_id, current_user, db)

    transcripts = db.query(Transcript).filter(Transcript.video_id == video_id).order_by(Transcript.start_time.asc()).all()
    if not transcripts:
        raise HTTPException(status_code=400, detail="No transcripts found for this video. Please ensure the video has transcripts.")

    transcripts_data = [
        {
            "start_time": t.start_time,
            "end_time": t.end_time,
            "text": t.text,
            "segment_id": t.segment_id
        }
        for t in transcripts
    ]

    frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.frame_index.asc()).all()
    frames_data = [
        {
            "id": f.id,
            "timestamp_formatted": f.timestamp_formatted,
            "visual_description": f.visual_description
        }
        for f in frames
    ]

    generated = cloud_ai_service.generate_quiz(
        transcripts_data,
        video.title,
        num_questions=num_questions,
        frames=frames_data
    )

    # Clear old quiz questions for this video
    db.query(Quiz).filter(Quiz.video_id == video_id).delete()
    db.commit()

    saved_quizzes = []
    for item in generated:
        q_record = Quiz(
            video_id=video_id,
            question=item["question"],
            options=json.dumps(item["options"]),
            correct_answer=item["correct_answer"],
            explanation=item.get("explanation", ""),
            source_transcript=item.get("source_transcript"),
            timestamp=item.get("timestamp"),
            question_type=item.get("question_type", "conceptual")
        )
        db.add(q_record)
        saved_quizzes.append(q_record)
    db.commit()

    return [format_quiz_response(q) for q in saved_quizzes]


@router.post("/videos/{video_id}/quizzes/submit", response_model=QuizSubmissionResponse, tags=["Quizzes"])
def submit_video_quizzes(
    video_id: int,
    submission: QuizSubmissionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Allow students to submit answers for an owned video.
    """
    video = get_user_video_or_404(video_id, current_user, db)

    quizzes = db.query(Quiz).filter(Quiz.video_id == video_id).order_by(Quiz.id.asc()).all()
    if not quizzes:
        raise HTTPException(status_code=400, detail="No quiz questions found for this video.")

    answers_map = {}
    if isinstance(submission.answers, list):
        for item in submission.answers:
            answers_map[int(item.quiz_id)] = item.selected_option.strip().upper()
    elif isinstance(submission.answers, dict):
        for k, v in submission.answers.items():
            try:
                answers_map[int(k)] = str(v).strip().upper()
            except ValueError:
                pass

    score = 0
    results = []

    for q in quizzes:
        user_choice = answers_map.get(q.id)
        is_corr = (user_choice == q.correct_answer.strip().upper()) if user_choice else False
        if is_corr:
            score += 1

        results.append(QuizEvaluationResult(
            quiz_id=q.id,
            question=q.question,
            selected_option=user_choice,
            correct_answer=q.correct_answer.strip().upper(),
            is_correct=is_corr,
            explanation=q.explanation
        ))

    total = len(quizzes)
    percentage = round((score / total) * 100, 1) if total > 0 else 0.0

    return QuizSubmissionResponse(
        score=score,
        total=total,
        percentage=percentage,
        results=results
    )


@router.post("/chat", response_model=ChatResponse, tags=["RAG Chat"])
def chat_with_lecture(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    RAG Chat with Lecture Video after verifying ownership.
    """
    video = get_user_video_or_404(request.video_id, current_user, db)

    if not request.question or not request.question.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question cannot be empty."
        )

    result = rag_service.answer_question(
        video_id=request.video_id,
        question=request.question.strip(),
        top_k=request.top_k or 3,
        conversation_id=request.conversation_id,
        user_id=current_user.id,
        db=db
    )
    return result


@router.get("/videos/{video_id}/chunks", response_model=List[TranscriptChunkResponse], tags=["Videos"])
async def get_video_chunks(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve all indexed RAG text chunks and timestamp bounds for an owned video."""
    get_user_video_or_404(video_id, current_user, db)
    chunks = db.query(TranscriptChunk).filter(TranscriptChunk.video_id == video_id).order_by(TranscriptChunk.chunk_index.asc()).all()
    if not chunks:
        chunks = rag_service.index_video_transcripts(video_id, db)
    return chunks


@router.post("/videos/{video_id}/reindex", tags=["Videos"])
def reindex_video(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Force re-index the RAG chunks for an owned video.
    """
    video = get_user_video_or_404(video_id, current_user, db)
    transcript_count = db.query(Transcript).filter(Transcript.video_id == video_id).count()
    if transcript_count == 0:
        raise HTTPException(status_code=400, detail="No transcripts found for this video. Process the video first.")
    chunks = rag_service.index_video_transcripts(video_id, db)
    return {
        "video_id": video_id,
        "chunks_created": len(chunks),
        "message": f"Successfully re-indexed {len(chunks)} RAG chunks for video '{video.title}'."
    }


@router.get("/search", tags=["Search"])
def search_learning_content(
    q: str = "",
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Search across the authenticated user's videos, transcripts, OCR frame text, and study notes.
    Strictly isolated to current_user.id.
    """
    query_str = (q or "").strip()
    if not query_str:
        return {"results": []}

    pattern = f"%{query_str}%"
    results = []

    # 1. Videos
    videos = (
        db.query(Video)
        .filter(Video.user_id == current_user.id, Video.title.ilike(pattern))
        .limit(5)
        .all()
    )
    for v in videos:
        results.append({
            "type": "video",
            "video_id": v.id,
            "video_title": v.title,
            "preview": f"Status: {v.status}",
            "timestamp": None,
            "timestamp_formatted": None
        })

    # 2. Transcripts
    transcripts = (
        db.query(Transcript, Video.title)
        .join(Video, Transcript.video_id == Video.id)
        .filter(Video.user_id == current_user.id, Transcript.text.ilike(pattern))
        .limit(8)
        .all()
    )
    for t, v_title in transcripts:
        sec = int(t.start_time or 0)
        ts_fmt = f"{sec // 60:02d}:{sec % 60:02d}"
        results.append({
            "type": "transcript",
            "video_id": t.video_id,
            "video_title": v_title,
            "preview": t.text,
            "timestamp": t.start_time,
            "timestamp_formatted": ts_fmt
        })

    # 3. OCR Frame Text
    frames = (
        db.query(VideoFrame, Video.title)
        .join(Video, VideoFrame.video_id == Video.id)
        .filter(Video.user_id == current_user.id, VideoFrame.ocr_text.ilike(pattern))
        .limit(6)
        .all()
    )
    for f, v_title in frames:
        sec = int(f.timestamp or 0)
        ts_fmt = f"{sec // 60:02d}:{sec % 60:02d}"
        results.append({
            "type": "ocr",
            "video_id": f.video_id,
            "video_title": v_title,
            "preview": f.ocr_text,
            "timestamp": f.timestamp,
            "timestamp_formatted": ts_fmt
        })

    # 4. Study Notes
    notes = (
        db.query(Note, Video.title)
        .join(Video, Note.video_id == Video.id)
        .filter(
            Video.user_id == current_user.id,
            (Note.title.ilike(pattern)) | (Note.description.ilike(pattern))
        )
        .limit(6)
        .all()
    )
    for n, v_title in notes:
        results.append({
            "type": "note",
            "video_id": n.video_id,
            "video_title": v_title,
            "preview": f"{n.title}: {(n.description or '')[:140]}",
            "timestamp": None,
            "timestamp_formatted": n.timestamp
        })

    return {"results": results[:limit]}


@router.get("/chat/debug", tags=["RAG Chat"])
def debug_rag(
    video_id: int,
    question: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Debug endpoint for an owned video.
    """
    video = get_user_video_or_404(video_id, current_user, db)
    if not video:
        raise HTTPException(status_code=404, detail=f"Video {video_id} not found.")

    chunks = rag_service.retrieve_relevant_chunks(
        video_id=video_id,
        query=question,
        top_k=5,
        db=db
    )

    # Show transcript count and chunk count
    transcript_count = db.query(Transcript).filter(Transcript.video_id == video_id).count()
    chunk_count = db.query(TranscriptChunk).filter(TranscriptChunk.video_id == video_id).count()

    # Sample transcript text
    sample_transcripts = db.query(Transcript).filter(Transcript.video_id == video_id).limit(3).all()
    sample_text = [{"time": f"{t.start_time:.0f}s", "text": t.text[:120]} for t in sample_transcripts]

    return {
        "video_id": video_id,
        "video_title": video.title,
        "video_status": video.status,
        "transcript_count": transcript_count,
        "chunk_count": chunk_count,
        "sample_transcripts": sample_text,
        "question": question,
        "retrieved_chunks": [
            {
                "chunk_index": c["chunk_index"],
                "timestamp": c["timestamp_formatted"],
                "relevance_score": c["relevance_score"],
                "text_preview": c["text"][:200]
            }
            for c in chunks
        ]
    }

