from fastapi import APIRouter
from io import BytesIO
from fastapi import Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.models import StudyNote, VideoFrame, User
from app.services.study_notes_export import build_docx, build_pdf, safe_filename
from app.api.ownership import get_user_video_or_404

router = APIRouter()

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
