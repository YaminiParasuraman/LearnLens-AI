from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.api.deps import get_db
from app.models.video import Video, ChatMessage
from app.schemas.chat import ChatQueryRequest, ChatQueryResponse, ChatMessageResponse
from app.services.rag_service import rag_service

router = APIRouter(prefix="/chat", tags=["Chat & RAG"])


@router.post("/query", response_model=ChatQueryResponse)
def query_video(payload: ChatQueryRequest, db: Session = Depends(get_db)):
    """
    RAG endpoint: query video transcript and return AI answer with timestamp sources.
    """
    video = db.query(Video).filter(Video.id == payload.video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    result = rag_service.answer_question(video_id=payload.video_id, question=payload.question)

    # Save to history
    chat_entry = ChatMessage(
        video_id=payload.video_id,
        sender="assistant",
        message=result["answer"],
        sources=str(result["sources"])
    )
    db.add(chat_entry)
    db.commit()

    return ChatQueryResponse(
        answer=result["answer"],
        sources=result["sources"]
    )


@router.get("/history/{video_id}", response_model=List[ChatMessageResponse])
def get_chat_history(video_id: int, db: Session = Depends(get_db)):
    """Get chat history for a video."""
    return db.query(ChatMessage).filter(ChatMessage.video_id == video_id).order_by(ChatMessage.created_at.asc()).all()

