from fastapi import APIRouter
from typing import List
from fastapi import Depends
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.models import TranscriptChunk, User
from app.schemas.schemas import TranscriptChunkResponse
from app.api.ownership import get_user_video_or_404

router = APIRouter()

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
