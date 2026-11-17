from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
from typing import List
import shutil
from pathlib import Path

from app.api.deps import get_db
from app.core.config import settings
from app.models.video import Video
from app.schemas.video import VideoResponse, VideoDetailResponse
from app.services.video_service import video_service

router = APIRouter(prefix="/videos", tags=["Videos"])


@router.get("/", response_model=List[VideoResponse])
def list_videos(db: Session = Depends(get_db)):
    """List all uploaded videos."""
    return db.query(Video).order_by(Video.created_at.desc()).all()


@router.post("/upload", response_model=VideoResponse)
def upload_video(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Upload a video file, stream it directly to disk (avoiding memory spike),
    and register metadata in SQLite.
    """
    upload_dir = settings.upload_path
    file_path = upload_dir / file.filename

    # Save to disk using chunks to keep RAM usage minimal
    with file_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Lightweight metadata extraction
    proc_info = video_service.process_uploaded_video(file_path)

    video = Video(
        title=file.filename,
        file_path=str(file_path),
        duration=proc_info.get("duration"),
        status="uploaded"
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    return video


@router.get("/{video_id}", response_model=VideoDetailResponse)
def get_video(video_id: int, db: Session = Depends(get_db)):
    """Get video details and transcript chunks."""
    video = db.query(Video).filter(Video.id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return video

