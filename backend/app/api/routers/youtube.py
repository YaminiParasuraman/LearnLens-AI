from fastapi import APIRouter
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.models import Video, User
from app.schemas.schemas import VideoResponse, YouTubeVideoRequest
from app.services.video_processor import video_processor

router = APIRouter()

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

    from app.core.config import settings
    if settings.USE_REMOTE_YOUTUBE_WORKER:
        from app.models.models import ProcessingJob
        job = ProcessingJob(
            video_id=video.id,
            user_id=current_user.id,
            status="queued",
            current_stage="Waiting for local YouTube worker",
            progress_percent=0,
        )
        video.status = "Processing"
        db.add(job)
        db.commit()
    else:
        # Start background processing on Render
        video_processor.process_video_task(video.id, frame_interval=request.frame_interval or 10)

    return video
