from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.models import User, Video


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
