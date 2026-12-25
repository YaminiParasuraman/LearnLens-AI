import logging
from fastapi import APIRouter
import json
import re
from typing import Any, Dict, List, Optional
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.models import Conversation, Message, Quiz, User
from app.schemas.schemas import ConversationResponse, ChatRequest, ChatResponse, ChatSourceResponse, VisualEvidenceResponse
from app.services.rag_service import rag_service
from app.services.ai_service import GroqAPIError, cloud_ai_service, question_requests_visual_evidence
from app.api.ownership import get_user_video_or_404
from app.api.v1.endpoints.helpers import _raise_groq_http_error
from app.api.v1.endpoints.quizzes import generate_video_quizzes

router = APIRouter()
logger = logging.getLogger("app.api.endpoints")
CHAT_CONTEXT_MESSAGE_LIMIT = 4

def _safe_question_for_log(question: str, limit: int = 200) -> str:
    value = " ".join((question or "").split())
    value = re.sub(
        r"(?i)\b(?:gsk_[A-Za-z0-9_-]+|AIza[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{16,})\b",
        "[REDACTED]",
        value,
    )
    value = re.sub(
        r"(?i)\b(api[_ -]?key|access[_ -]?token|password|secret)\b\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        value,
    )
    return value[:limit]

def _load_recent_conversation_context(db: Session, conversation_id: int) -> List[Dict[str, str]]:
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(CHAT_CONTEXT_MESSAGE_LIMIT)
        .all()
    )
    messages.reverse()
    return [{"sender": message.sender, "text": message.text} for message in messages]

def _is_quiz_generation_request(question: str) -> bool:
    starts_with_action = re.match(
        r"^\s*(?:(?:please|can you|could you)\s+)?(?:generate|create|make|build)\b",
        question,
        flags=re.IGNORECASE,
    )
    requests_questions = re.search(
        r"\b(?:questions?|quiz|mcqs?|multiple[\s-]?choice)\b",
        question,
        flags=re.IGNORECASE,
    )
    return bool(starts_with_action and requests_questions)

def _format_quiz_questions_for_chat(quiz_items: List[Quiz]) -> Optional[str]:
    formatted_questions = []
    for quiz in quiz_items:
        question = str(getattr(quiz, "question", "") or "").strip()
        if not question:
            continue

        options = getattr(quiz, "options", [])
        if isinstance(options, str):
            try:
                options = json.loads(options)
            except json.JSONDecodeError:
                options = []
        if isinstance(options, dict):
            options = list(options.items())
        if not isinstance(options, list):
            options = []

        lines = [f"{len(formatted_questions) + 1}. {question}"]
        for index, option in enumerate(options):
            if isinstance(option, dict):
                option_id = str(option.get("id") or chr(65 + index)).strip()
                option_text = str(option.get("text") or "").strip()
            elif isinstance(option, (list, tuple)) and len(option) == 2:
                option_id = str(option[0]).strip()
                option_text = str(option[1]).strip()
            else:
                option_id = chr(65 + index)
                option_text = str(option).strip()
            if option_text:
                lines.append(f"   {option_id}. {option_text}")
        formatted_questions.append("\n".join(lines))

    if not formatted_questions:
        return None
    return (
        f"I generated {len(formatted_questions)} practice questions from this video. "
        "Correct answers are hidden so you can test yourself. You can also take this quiz "
        "in the Quiz Generator.\n\n"
        + "\n\n".join(formatted_questions)
    )

def _persist_chat_exchange(
    db: Session,
    conversation: Optional[Conversation],
    current_user: User,
    video_id: int,
    video_title: str,
    question: str,
    ai_result: Dict[str, Any],
    include_timestamps: bool,
    include_transcript_evidence: bool,
):
    if not conversation:
        conversation = Conversation(
            user_id=current_user.id,
            video_id=video_id,
            title=f"Chat on {video_title}",
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    user_message = Message(
        conversation_id=conversation.id,
        sender="user",
        text=question,
    )
    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    found = ai_result.get("found_in_lecture", True)
    assistant_message = Message(
        conversation_id=conversation.id,
        sender="assistant",
        text=ai_result.get("answer", ""),
        evidence_timestamp=ai_result.get("primary_timestamp")
        if include_timestamps and found
        else None,
        evidence_text=ai_result.get("primary_evidence")
        if include_transcript_evidence and found
        else None,
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)
    return conversation, assistant_message

def _log_chat_failure(
    stage: str,
    error: Exception,
    video_id: Optional[int] = None,
) -> None:
    operation = getattr(error, "operation", None)
    model = getattr(error, "model", None)
    status_code = getattr(error, "status_code", None)
    request_id = getattr(error, "request_id", None)
    provider_error = getattr(error, "provider_message", None)
    stage_by_operation = {
        "Question interpretation": "question interpretation",
        "RAG evidence verification": "RAG evidence verification",
        "RAG answer": "RAG answer generation",
        "RAG answer grounding verification": "RAG answer grounding verification",
    }
    failure_stage = stage_by_operation.get(operation, stage)
    safe_detail = provider_error or "details omitted to protect request data"
    safe_traceback_error = RuntimeError(
        f"{type(error).__name__}: {safe_detail}"
    )
    logger.error(
        "Chat pipeline failed video_id=%s stage=%s operation=%s selected_model=%s "
        "exception_class=%s provider_status_code=%s request_id=%s provider_error=%s",
        video_id,
        failure_stage,
        operation,
        model,
        type(error).__name__,
        status_code,
        request_id,
        safe_detail,
        exc_info=(
            type(safe_traceback_error),
            safe_traceback_error,
            error.__traceback__,
        ),
    )

@router.get("/conversations", response_model=List[ConversationResponse], tags=["Conversations"])
async def list_conversations(
    video_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List conversations for the authenticated user, optionally filtered by video_id."""
    query = db.query(Conversation).filter(Conversation.user_id == current_user.id)
    if video_id is not None:
        query = query.filter(Conversation.video_id == video_id)
    return query.all()

@router.get("/conversations/{conversation_id}", response_model=ConversationResponse, tags=["Conversations"])
async def get_conversation_detail(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve a single conversation belonging to the user."""
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conv

@router.delete("/conversations/{conversation_id}", tags=["Conversations"])
async def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a conversation and its messages belonging to the authenticated user."""
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    db.query(Message).filter(Message.conversation_id == conversation_id).delete(synchronize_session=False)
    db.delete(conv)
    db.commit()
    return {"detail": "Conversation deleted", "id": conversation_id}

@router.post("/chat", response_model=ChatResponse, tags=["RAG Chat"])
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Handle chat queries respecting user preferences.

    Steps:
    1. Verify video ownership.
    2. Retrieve relevant transcript chunks.
    3. Optionally retrieve visual evidence (first matching frame).
    4. Call cloud AI service to generate answer with preferences.
    5. Persist conversation/message.
    6. Build and return ChatResponse respecting toggles.
    """
    logger.info(
        "Chat request received request_video_id=%s conversation_id=%s",
        request.video_id,
        request.conversation_id if request.conversation_id is not None else "none",
    )
    # 1. Verify the explicitly selected video belongs to the user.
    video = get_user_video_or_404(request.video_id, current_user, db)
    logger.info(
        "Chat video resolved request_video_id=%s resolved_video_id=%s",
        request.video_id,
        video.id,
    )
    saved_preferences = {}
    if getattr(current_user, "preferences", None):
        try:
            saved_preferences = json.loads(current_user.preferences)
        except Exception:
            saved_preferences = {}

    effective_answer_style = request.answer_style or saved_preferences.get("answerStyle") or "academic"
    effective_answer_length = request.answer_length or saved_preferences.get("answerLength") or "medium"
    effective_show_timestamps = (
        request.show_timestamps
        if request.show_timestamps is not None
        else saved_preferences.get("showTimestamps", True)
    )
    effective_show_transcript = (
        request.show_transcript_evidence
        if request.show_transcript_evidence is not None
        else saved_preferences.get("showTranscriptEvidence", True)
    )
    effective_show_visual = (
        request.show_visual_evidence
        if request.show_visual_evidence is not None
        else saved_preferences.get("showVisualEvidence", True)
    )
    effective_language = request.language or saved_preferences.get("language") or "automatic"
    effective_response_format = request.response_format or saved_preferences.get("responseFormat") or "paragraphs"
    effective_learning_mode = request.learning_mode or saved_preferences.get("learningMode") or "study"
    effective_include_examples = (
        request.include_examples
        if request.include_examples is not None
        else saved_preferences.get("includeExamples", True)
    )
    effective_include_code = (
        request.include_code_examples
        if request.include_code_examples is not None
        else saved_preferences.get("includeCodeExamples", False)
    )
    effective_explain_terms = (
        request.explain_technical_terms
        if request.explain_technical_terms is not None
        else saved_preferences.get("explainTechnicalTerms", True)
    )
    transcript_status = getattr(video, "transcript_status", "ready")
    if transcript_status in ("pending", "processing"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Transcript is still being processed. Please try again in a moment.",
        )
    if transcript_status == "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=getattr(video, "transcript_error", None)
            or "Transcript processing failed for this video.",
        )

    # Load context only from this user's conversation for the selected video.
    conv = None
    conversation_history: List[Dict[str, str]] = []
    if request.conversation_id is not None:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == request.conversation_id, Conversation.user_id == current_user.id)
            .first()
        )
        if conv and conv.video_id == video.id:
            conversation_history = _load_recent_conversation_context(db, conv.id)
            logger.info(
                "Chat conversation context loaded conversation_id=%s video_id=%s messages=%s",
                conv.id,
                video.id,
                len(conversation_history),
            )
        elif conv:
            logger.warning(
                "Chat conversation video mismatch conversation_id=%s "
                "conversation_video_id=%s selected_video_id=%s; starting a new conversation",
                conv.id,
                conv.video_id,
                video.id,
            )
            conv = None
        else:
            logger.info(
                "Chat conversation unavailable conversation_id=%s selected_video_id=%s; "
                "starting a new conversation",
                request.conversation_id,
                video.id,
            )

    if _is_quiz_generation_request(request.question):
        stage = "quiz generation"
        try:
            quiz_items = await generate_video_quizzes(
                video_id=request.video_id,
                current_user=current_user,
                db=db,
            )
        except HTTPException:
            raise
        except Exception as error:
            _log_chat_failure(stage, error)
            raise

        answer = _format_quiz_questions_for_chat(quiz_items)
        questions_generated = answer is not None
        if not questions_generated:
            answer = (
                "I couldn't generate valid practice questions from this video. "
                "Please try again after checking that the lecture transcript is ready."
            )
        ai_result = {
            "found_in_lecture": questions_generated,
            "answer": answer,
            "explanation": "Questions generated from the selected lecture.",
        }
        include_ts = effective_show_timestamps
        include_transcript_evidence = effective_show_transcript
        conv, assistant_msg = _persist_chat_exchange(
            db=db,
            conversation=conv,
            current_user=current_user,
            video_id=request.video_id,
            video_title=video.title,
            question=request.question,
            ai_result=ai_result,
            include_timestamps=include_ts,
            include_transcript_evidence=include_transcript_evidence,
        )
        return ChatResponse(
            answer=answer,
            explanation=ai_result["explanation"],
            evidence="",
            timestamp="",
            video_title=video.title,
            sources=[],
            found_in_lecture=ai_result["found_in_lecture"],
            conversation_id=conv.id,
            message_id=assistant_msg.id,
        )

    stage = "question interpretation"
    try:
        question_interpretation = cloud_ai_service.interpret_question(
            question=request.question,
            conversation_history=conversation_history,
            video_title=video.title,
        )
        retrieval_question = question_interpretation.standalone_question
        logger.info(
            "Chat stage=question_interpretation video_id=%s interpreted_question=%s "
            "query_variants=%s question_parts=%s fallback_used=%s fallback_reason=%s "
            "standalone_matches_original=%s",
            request.video_id,
            _safe_question_for_log(retrieval_question),
            len(question_interpretation.search_queries),
            len(question_interpretation.question_parts),
            question_interpretation.fallback_used,
            question_interpretation.fallback_reason or "none",
            retrieval_question.strip().casefold() == request.question.strip().casefold(),
        )

        # 2. Retrieve relevant chunks across the interpreted search facets.
        stage = "transcript retrieval"
        top_k = min(5, max(3, request.top_k or 3))
        chunks = rag_service.retrieve_question_chunks(
            video_id=request.video_id,
            question=request.question,
            retrieval_question=retrieval_question,
            top_k=top_k,
            db=db,
            search_queries=question_interpretation.search_queries,
            preserve_chronology=question_interpretation.chronological,
        )
        logger.info(
            "Chat stage=transcript_retrieval video_id=%s query_variants=%s "
            "retrieved_chunks=%s",
            request.video_id,
            len(question_interpretation.search_queries),
            len(chunks),
        )

        # 3. Retrieve visual evidence only for questions that refer to visual content.
        stage = "visual evidence retrieval"
        visual_evidence = None
        if effective_show_visual and question_requests_visual_evidence(
            request.question,
            retrieval_question,
            *question_interpretation.question_parts,
        ):
            visual_matches = rag_service.retrieve_relevant_frames(
                video_id=request.video_id,
                query=retrieval_question,
                top_k=1,
                db=db,
                threshold=0.50,
            )
            visual_evidence = visual_matches[0] if visual_matches else None
        else:
            logger.info(
                "Chat stage=visual_evidence_retrieval video_id=%s retrieved_frames=0 "
                "reason=not_requested_or_not_visual_question",
                video.id,
            )

        mismatched_transcript_video_evidence = sum(
            chunk.get("video_id") != request.video_id
            for chunk in chunks
        )
        visual_video_matches = (
            not visual_evidence
            or visual_evidence.get("video_id") == request.video_id
        )
        evidence_belongs_to_selected_video = (
            bool(chunks or visual_evidence)
            and mismatched_transcript_video_evidence == 0
            and visual_video_matches
        )
        logger.info(
            "Chat stage=evidence_selection video_id=%s evidence_empty=%s "
            "transcript_chunks=%s visual_evidence=%s mismatched_video_chunks=%s "
            "visual_video_matches=%s all_evidence_matches_selected_video=%s",
            request.video_id,
            not chunks and not visual_evidence,
            len(chunks),
            bool(visual_evidence),
            mismatched_transcript_video_evidence,
            visual_video_matches,
            evidence_belongs_to_selected_video,
        )

        # 4. Call AI service
        stage = "RAG answer generation"
        ai_result = cloud_ai_service.generate_rag_answer(
            question=request.question,
            video_title=video.title,
            evidence_chunks=chunks,
            visual_evidence=visual_evidence,
            answer_style=effective_answer_style,
            answer_length=effective_answer_length,
            show_timestamps=effective_show_timestamps,
            show_transcript_evidence=effective_show_transcript,
            retrieval_question=retrieval_question,
            conversation_history=conversation_history,
            question_parts=question_interpretation.question_parts,
            video_id=video.id,
            language=effective_language,
            response_format=effective_response_format,
            learning_mode=effective_learning_mode,
            include_examples=effective_include_examples,
            include_code_examples=effective_include_code,
            explain_technical_terms=effective_explain_terms,
        )
    except GroqAPIError as error:
        _log_chat_failure(stage, error, video_id=request.video_id)
        http_status = error.status_code if error.status_code in (429, 503) else 502
        raise HTTPException(status_code=http_status, detail=str(error)) from error
    except Exception as error:
        _log_chat_failure(stage, error, video_id=request.video_id)
        raise
    found = ai_result.get("found_in_lecture", True)
    fallback_reason = (
        _safe_question_for_log(str(ai_result.get("explanation") or "unspecified"))
        if not found
        else "none"
    )
    logger.info(
        "Chat pipeline final video_id=%s retrieved_chunks=%s visual_evidence=%s "
        "found_in_lecture=%s http_status=200 outcome=%s fallback_reason=%s",
        request.video_id,
        len(chunks),
        bool(visual_evidence),
        found,
        "grounded_answer" if found else "evidence_or_grounding_rejected",
        fallback_reason,
    )
    include_ts = request.show_timestamps if request.show_timestamps is not None else True
    include_transcript_evidence = (
        request.show_transcript_evidence
        if request.show_transcript_evidence is not None
        else True
    )

    # 5. Persist conversation/message
    conv, assistant_msg = _persist_chat_exchange(
        db=db,
        conversation=conv,
        current_user=current_user,
        video_id=request.video_id,
        video_title=video.title,
        question=request.question,
        ai_result=ai_result,
        include_timestamps=include_ts,
        include_transcript_evidence=include_transcript_evidence,
    )

    # 6. Build response model
    primary_chunk = chunks[0] if chunks else None
    primary_start_time = ai_result.get("primary_start_time")
    primary_end_time = ai_result.get("primary_end_time")
    if primary_start_time is None and chunks:
        primary_evidence = ai_result.get("primary_evidence", "")
        cited_chunk = next(
            (
                chunk
                for chunk in chunks
                if primary_evidence
                and primary_evidence in str(chunk.get("text", ""))
            ),
            primary_chunk if not ai_result.get("primary_timestamp") else None,
        )
        if cited_chunk:
            primary_start_time = cited_chunk["start_time"]
            primary_end_time = cited_chunk["end_time"]
    evidence_sources = ai_result.get("evidence_sources")
    if not isinstance(evidence_sources, list):
        evidence_sources = chunks
    visual_evidence_verified = ai_result.get("visual_evidence_verified")
    if visual_evidence_verified is None:
        visual_evidence_verified = bool(ai_result.get("visual_explanation"))

    response = ChatResponse(
        answer=ai_result.get("answer", ""),
        explanation=ai_result.get("explanation", ""),
        evidence=ai_result.get("primary_evidence", "")
        if include_transcript_evidence and found
        else "",
        timestamp=ai_result.get("primary_timestamp", "") if include_ts and found else "",
        start_time=primary_start_time if (found and include_ts) else None,
        end_time=primary_end_time if (found and include_ts) else None,
        video_title=video.title,
        sources=[
            ChatSourceResponse(
                source_id=ch.get("source_id"),
                chunk_id=ch["chunk_id"],
                video_id=ch.get("video_id") or request.video_id,
                video_title=video.title,
                start_time=ch["start_time"],
                end_time=ch.get("end_time", ch["start_time"]),
                timestamp=ch.get("timestamp", ch.get("timestamp_formatted", "")),
                text=ch["text"],
                relevance_score=ch.get("relevance_score"),
            )
            for ch in (evidence_sources if found else [])
        ],
        found_in_lecture=ai_result.get("found_in_lecture", True),
        conversation_id=conv.id,
        message_id=assistant_msg.id,
        visual_evidence=VisualEvidenceResponse(
            frame_id=visual_evidence["frame_id"],
            frame_index=visual_evidence["frame_index"],
            video_id=request.video_id,
            timestamp=visual_evidence["timestamp"],
            timestamp_formatted=visual_evidence["timestamp_formatted"],
            image_url=visual_evidence["image_url"],
            visual_description=ai_result.get("visual_explanation")
            or visual_evidence["visual_description"],
            ocr_text=visual_evidence.get("ocr_text"),
            relevance_score=None,
        )
        if visual_evidence
        and effective_show_visual
        and visual_evidence_verified
        else None,
    )
    return response
