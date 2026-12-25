import logging
from fastapi import APIRouter
import json
from typing import Dict, List
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.models import Video, Transcript, Quiz, VideoFrame, User
from app.schemas.schemas import QuizResponse, QuizSubmissionRequest, QuizSubmissionResponse, QuizEvaluationResult
from app.services.ai_service import GroqAPIError, cloud_ai_service
from app.services.quiz_generator import InsufficientQuizContentError, InvalidQuizResponseError, normalize_quiz_response
from app.api.ownership import get_user_video_or_404
from app.api.v1.endpoints.helpers import _raise_groq_http_error

router = APIRouter()
logger = logging.getLogger("app.api.endpoints")

@router.get("/quizzes", response_model=List[QuizResponse], tags=["Quizzes"])
async def list_all_quizzes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all quizzes for the authenticated user across all their videos."""
    query = (
        db.query(Quiz)
        .join(Video)
        .filter(Video.owner_user_id == current_user.id)
    )
    return query.all()

@router.get("/videos/{video_id}/quizzes", response_model=List[QuizResponse], tags=["Quizzes"])
async def get_video_quizzes(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve quizzes for a specific video belonging to the user."""
    video = get_user_video_or_404(video_id, current_user, db)
    return (
        db.query(Quiz)
        .filter(Quiz.video_id == video.id)
        .all()
    )

@router.post("/videos/{video_id}/quizzes/generate", response_model=List[QuizResponse], tags=["Quizzes"])
async def generate_video_quizzes(
    video_id: int,
    num_questions: int = 5,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate multiple-choice quiz questions for a video."""
    video = get_user_video_or_404(video_id, current_user, db)
    if isinstance(num_questions, bool) or not isinstance(num_questions, int) or not 1 <= num_questions <= 20:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="num_questions must be between 1 and 20.",
        )

    transcripts = (
        db.query(Transcript)
        .filter(Transcript.video_id == video.id)
        .order_by(Transcript.start_time.asc())
        .all()
    )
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
        }
        for f in frames
    ]

    has_transcript_evidence = any(
        isinstance(item.get("text"), str) and item["text"].strip()
        for item in transcript_dicts
    )
    has_frame_evidence = any(
        (isinstance(item.get("visual_description"), str) and item["visual_description"].strip())
        or (isinstance(item.get("ocr_text"), str) and item["ocr_text"].strip())
        for item in frame_dicts
    )
    if not has_transcript_evidence and not has_frame_evidence:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cannot generate quizzes: this video has no usable transcript or slide evidence yet.",
        )

    try:
        generated_quiz_items = cloud_ai_service.generate_quiz(
            transcripts=transcript_dicts,
            video_title=video.title,
            num_questions=num_questions,
            frames=frame_dicts
        )
    except InsufficientQuizContentError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except GroqAPIError as error:
        _raise_groq_http_error(error)
    except Exception as error:
        logger.exception(
            "Quiz generation failed for video_id=%s exception_class=%s",
            video_id,
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Quiz generation failed due to an AI service error. Please try again.",
        )

    try:
        normalized_quiz_items = normalize_quiz_response(
            generated_quiz_items,
            minimum_questions=1,
            maximum_questions=num_questions,
        )
    except (InvalidQuizResponseError, TypeError, ValueError) as error:
        logger.warning(
            "Quiz generation returned invalid data for video_id=%s exception_class=%s",
            video_id,
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Quiz generation returned invalid questions. Please try again.",
        ) from error

    created_quizzes = []
    try:
        db.query(Quiz).filter(Quiz.video_id == video.id).delete()
        for item in normalized_quiz_items:
            quiz_obj = Quiz(
                video_id=video.id,
                question=item["question"],
                options=json.dumps(item["options"]),
                correct_answer=item["correct_answer"],
                explanation=item["explanation"],
                source_transcript=item["source_transcript"],
                timestamp=item["timestamp"],
                question_type=item["question_type"],
            )
            db.add(quiz_obj)
            created_quizzes.append(quiz_obj)

        db.commit()
        for quiz in created_quizzes:
            db.refresh(quiz)
    except Exception as error:
        db.rollback()
        logger.exception(
            "Quiz persistence failed for video_id=%s exception_class=%s",
            video_id,
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Generated quiz questions could not be saved. Please try again.",
        ) from error

    return created_quizzes

@router.post("/videos/{video_id}/quizzes/submit", response_model=QuizSubmissionResponse, tags=["Quizzes"])
async def submit_video_quizzes(
    video_id: int,
    submission: QuizSubmissionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Evaluate submitted quiz answers against database answers."""
    video = get_user_video_or_404(video_id, current_user, db)

    # Map answers from list or dict format
    answer_map: Dict[int, str] = {}
    if isinstance(submission.answers, list):
        for item in submission.answers:
            answer_map[item.quiz_id] = item.selected_option.strip().upper()
    elif isinstance(submission.answers, dict):
        for k, v in submission.answers.items():
            try:
                answer_map[int(k)] = str(v).strip().upper()
            except ValueError:
                pass

    quizzes = db.query(Quiz).filter(Quiz.video_id == video.id).all()
    if not quizzes:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No quizzes found for this video")

    results = []
    correct_count = 0

    for q in quizzes:
        user_choice = answer_map.get(q.id)
        is_correct = bool(user_choice and user_choice == q.correct_answer.strip().upper())
        if is_correct:
            correct_count += 1

        results.append(
            QuizEvaluationResult(
                quiz_id=q.id,
                question=q.question,
                selected_option=user_choice,
                correct_answer=q.correct_answer.strip().upper(),
                is_correct=is_correct,
                explanation=q.explanation
            )
        )

    total = len(quizzes)
    score_pct = round((correct_count / total * 100.0), 2) if total > 0 else 0.0

    return QuizSubmissionResponse(
        score=correct_count,
        total=total,
        percentage=score_pct,
        results=results
    )
