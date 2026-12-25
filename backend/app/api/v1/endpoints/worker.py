import base64
import logging
import os
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, verify_worker_token
from app.core.config import settings
from app.models.models import ProcessingJob, Transcript, Video, VideoFrame
from app.services.rag_service import rag_service
from app.services.supabase_storage import supabase_storage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/worker", tags=["Worker"])


class ClaimJobRequest(BaseModel):
    worker_id: str = Field(..., min_length=1, max_length=120)


class HeartbeatRequest(BaseModel):
    worker_id: str = Field(..., min_length=1, max_length=120)
    progress_percent: Optional[int] = Field(None, ge=0, le=100)
    current_stage: Optional[str] = Field(None, max_length=120)


class TranscriptSegmentPayload(BaseModel):
    segment_id: Optional[str] = None
    start_time: float
    end_time: float
    text: str
    source_type: str = "youtube_captions"


class FramePayload(BaseModel):
    frame_number: int
    timestamp_seconds: float
    timestamp_formatted: Optional[str] = None
    filename: str
    image_base64: Optional[str] = None
    storage_key: Optional[str] = None
    ocr_text: Optional[str] = None


class CompleteJobRequest(BaseModel):
    worker_id: str = Field(..., min_length=1, max_length=120)
    title: Optional[str] = None
    duration: Optional[float] = None
    transcript_source: str = "youtube_captions"
    segments: List[TranscriptSegmentPayload] = Field(default_factory=list)
    frames: List[FramePayload] = Field(default_factory=list)


class FailJobRequest(BaseModel):
    worker_id: str = Field(..., min_length=1, max_length=120)
    error_message: str = Field(..., min_length=1, max_length=2000)


def _requeue_expired_jobs(db: Session, now: datetime) -> None:
    expired = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.status == "processing",
            ProcessingJob.lease_expires_at.isnot(None),
            ProcessingJob.lease_expires_at < now,
        )
        .all()
    )
    for job in expired:
        job.retry_count = (job.retry_count or 0) + 1
        if job.retry_count < (job.max_retries or 3):
            job.status = "queued"
            job.worker_id = None
            job.lease_expires_at = None
            job.current_stage = "Re-queued after worker lease expired"
        else:
            job.status = "failed"
            job.ended_at = now
            job.error_message = "Worker lease expired after maximum retries."
            video = db.query(Video).filter(Video.id == job.video_id).first()
            if video:
                video.status = "Failed"
                video.error_message = job.error_message
    if expired:
        db.commit()


@router.post("/jobs/claim")
def claim_youtube_job(
    payload: ClaimJobRequest,
    _: str = Depends(verify_worker_token),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    _requeue_expired_jobs(db, now)

    query = (
        db.query(ProcessingJob)
        .join(Video, Video.id == ProcessingJob.video_id)
        .filter(
            ProcessingJob.status == "queued",
            Video.mime_type == "video/youtube",
        )
        .order_by(ProcessingJob.created_at.asc(), ProcessingJob.id.asc())
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)

    job = query.first()
    if not job:
        return {"job": None}

    video = db.query(Video).filter(Video.id == job.video_id).first()
    if not video:
        job.status = "failed"
        job.error_message = "Associated video not found."
        db.commit()
        return {"job": None}

    job.status = "processing"
    job.worker_id = payload.worker_id
    job.started_at = job.started_at or now
    job.last_heartbeat_at = now
    job.lease_expires_at = now + timedelta(seconds=settings.WORKER_LEASE_SECONDS)
    job.current_stage = "Claimed by local YouTube worker"
    video.status = "Processing"
    video.error_message = None
    db.commit()
    db.refresh(job)

    return {
        "job": {
            "job_id": job.id,
            "video_id": video.id,
            "source_url": video.source_url or video.file_path,
            "frame_interval": video.frame_interval or 10,
            "title": video.title,
        }
    }


def _get_owned_processing_job(db: Session, job_id: int, worker_id: str) -> ProcessingJob:
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    if job.worker_id != worker_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Job is not owned by this worker.")
    if job.status != "processing":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Job is in '{job.status}' state.")
    return job


@router.post("/jobs/{job_id}/heartbeat")
def heartbeat_youtube_job(
    job_id: int,
    payload: HeartbeatRequest,
    _: str = Depends(verify_worker_token),
    db: Session = Depends(get_db),
):
    job = _get_owned_processing_job(db, job_id, payload.worker_id)
    now = datetime.utcnow()
    lease_expires_at = now + timedelta(seconds=settings.WORKER_LEASE_SECONDS)
    job.last_heartbeat_at = now
    job.lease_expires_at = lease_expires_at
    if payload.progress_percent is not None:
        job.progress_percent = payload.progress_percent
    if payload.current_stage is not None:
        job.current_stage = payload.current_stage
    db.commit()
    return {"status": "ok", "lease_expires_at": lease_expires_at.isoformat() if lease_expires_at else None}


@router.post("/jobs/{job_id}/complete")
def complete_youtube_job(
    job_id: int,
    payload: CompleteJobRequest,
    _: str = Depends(verify_worker_token),
    db: Session = Depends(get_db),
):
    job = _get_owned_processing_job(db, job_id, payload.worker_id)
    video = db.query(Video).filter(Video.id == job.video_id).first()
    if not video:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")

    now = datetime.utcnow()
    if payload.title:
        video.title = payload.title
    if payload.duration is not None:
        video.duration = float(payload.duration)

    # Store transcript segments
    db.query(Transcript).filter(Transcript.video_id == video.id).delete()
    for idx, seg in enumerate(payload.segments, start=100):
        db.add(
            Transcript(
                video_id=video.id,
                segment_id=seg.segment_id or f"#{idx}",
                start_time=float(seg.start_time),
                end_time=float(seg.end_time),
                text=seg.text,
                source_type=seg.source_type or payload.transcript_source,
            )
        )
    video.transcript_status = "completed" if payload.segments else "unavailable"

    # Store extracted frames
    db.query(VideoFrame).filter(VideoFrame.video_id == video.id).delete()
    for frame in payload.frames:
        safe_name = os.path.basename(frame.filename)
        stored_path = frame.storage_key or f"frames/{video.id}/{safe_name}"
        if frame.image_base64:
            raw_bytes = base64.b64decode(frame.image_base64)
            if supabase_storage.is_configured:
                supabase_storage.upload_bytes(raw_bytes, stored_path, content_type="image/jpeg")
            else:
                local_dir = os.path.join(settings.FRAMES_DIR, str(video.id))
                os.makedirs(local_dir, exist_ok=True)
                local_path = os.path.join(local_dir, safe_name)
                with open(local_path, "wb") as f:
                    f.write(raw_bytes)
                stored_path = local_path

        db.add(
            VideoFrame(
                video_id=video.id,
                frame_index=frame.frame_number,
                timestamp=float(frame.timestamp_seconds),
                timestamp_formatted=frame.timestamp_formatted or f"{int(frame.timestamp_seconds // 60):02d}:{int(frame.timestamp_seconds % 60):02d}",
                filename=safe_name,
                file_path=stored_path,
                ocr_text=frame.ocr_text,
            )
        )
    video.frames_status = "completed" if payload.frames else "unavailable"
    db.commit()

    # Run existing chunking, embedding, and RAG indexing pipeline
    if payload.segments:
        rag_service.index_video_transcripts(video.id, db)
        video.embedding_status = "completed"
    if payload.frames:
        rag_service.index_video_frames(video.id, db)

    video.status = "Completed"
    video.error_message = None
    video.transcript_error = None
    video.frames_error = None
    job.status = "completed"
    job.progress_percent = 100
    job.current_stage = "Completed"
    job.ended_at = now
    job.lease_expires_at = None
    db.commit()

    return {"status": "completed", "video_id": video.id, "segments": len(payload.segments), "frames": len(payload.frames)}


@router.post("/jobs/{job_id}/fail")
def fail_youtube_job(
    job_id: int,
    payload: FailJobRequest,
    _: str = Depends(verify_worker_token),
    db: Session = Depends(get_db),
):
    job = _get_owned_processing_job(db, job_id, payload.worker_id)
    now = datetime.utcnow()
    job.retry_count = (job.retry_count or 0) + 1
    job.error_message = payload.error_message[:2000]

    if job.retry_count < (job.max_retries or 3):
        job.status = "queued"
        job.worker_id = None
        job.lease_expires_at = None
        job.current_stage = f"Re-queued after failure (attempt {job.retry_count}/{job.max_retries})"
    else:
        job.status = "failed"
        job.ended_at = now
        job.lease_expires_at = None
        job.current_stage = "Failed"
        video = db.query(Video).filter(Video.id == job.video_id).first()
        if video:
            video.status = "Failed"
            video.error_message = job.error_message

    db.commit()
    return {"status": job.status, "retry_count": job.retry_count}
