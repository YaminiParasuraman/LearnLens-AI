import logging
from fastapi import APIRouter
import json
from typing import List
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.models import Video, Transcript, StudyNote, VideoFrame, User
from app.schemas.schemas import StudyNoteResponse
from app.services.ai_service import GroqAPIError, cloud_ai_service
from app.services.study_frame_filter import select_educational_frames
from app.api.ownership import get_user_video_or_404
from app.api.v1.endpoints.helpers import _raise_groq_http_error

router = APIRouter()
logger = logging.getLogger("app.api.endpoints")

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
