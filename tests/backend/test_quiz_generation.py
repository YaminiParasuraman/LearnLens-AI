import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.endpoints import generate_video_quizzes
from app.models.models import Base, Quiz, Transcript, Video, VideoFrame
from app.services.ai_service import (
    GROQ_GPT_OSS_MAX_COMPLETION_TOKENS,
    CloudAIService,
    GroqAPIError,
    _is_valid_json_value,
)
from app.services.quiz_generator import (
    InsufficientQuizContentError,
    InvalidQuizResponseError,
    generate_grounded_heuristic_quizzes,
    normalize_quiz_response,
    validate_quiz_question,
)


def _valid_question(index=0, timestamp="00:00", source="The lecture explains a distinct learning fact."):
    return {
        "question": f"What does source excerpt {index} explain?",
        "options": [
            {"id": "A", "text": "The answer from the source"},
            {"id": "B", "text": "A different source statement"},
            {"id": "C", "text": "Another distinct statement"},
            {"id": "D", "text": "A final distinct statement"},
        ],
        "correct_answer": "A",
        "explanation": "The quoted lecture evidence supports this answer.",
        "timestamp": timestamp,
        "source_transcript": source,
        "question_type": "conceptual",
    }


def _response_for(transcripts):
    return {"questions": [
        _valid_question(
            index=index,
            timestamp=f"{int(item['start_time']) // 60:02d}:{int(item['start_time']) % 60:02d}",
            source=item["text"],
        )
        for index, item in enumerate(transcripts)
    ]}


def test_heuristic_fallback_handles_null_frame_descriptions_and_uses_ocr():
    frames = [
        {
            "timestamp": index * 15,
            "visual_description": None if index == 0 else f"Slide {index} presents a distinct source fact.",
            "ocr_text": f"The displayed slide explains source fact number {index}.",
        }
        for index in range(4)
    ]

    quizzes = generate_grounded_heuristic_quizzes([], "Lecture", 4, frames=frames)

    assert len(quizzes) == 4
    assert all(validate_quiz_question(question) for question in quizzes)
    assert any("displayed slide explains source fact number 0" in question["source_transcript"] for question in quizzes)


def test_heuristic_fallback_reports_insufficient_evidence_instead_of_fabricating():
    with pytest.raises(InsufficientQuizContentError, match="not enough distinct"):
        generate_grounded_heuristic_quizzes(
            [None, {"text": None}, {"text": "   "}],
            "Lecture",
            frames=[{"visual_description": None, "ocr_text": None}],
        )


@pytest.mark.parametrize(
    "response",
    [
        lambda question: f"Here is the result: {json.dumps({'questions': [question]})} End.",
        lambda question: f"```json\n{json.dumps([question])}\n```",
        lambda question: json.dumps([question]),
    ],
)
def test_quiz_parser_accepts_wrapped_fenced_and_legacy_array_responses(response):
    question = _valid_question(timestamp=75, source="The lecture explains a distinct learning fact.")

    normalized = normalize_quiz_response(
        response(question),
        grounding_sources=["The lecture explains a distinct learning fact."],
        require_grounding=True,
        valid_timestamps=["01:15"],
        require_timestamp=True,
    )

    assert normalized[0]["timestamp"] == "01:15"
    assert normalized[0]["options"][0] == {"id": "A", "text": "The answer from the source"}


def test_quiz_parser_normalizes_string_options_and_correct_answer_text():
    question = _valid_question()
    question["options"] = ["Correct text", "Other one", "Other two", "Other three"]
    question["correct_answer"] = "Correct text"
    question.pop("explanation")
    question.pop("source_transcript")
    question.pop("timestamp")
    question.pop("question_type")

    normalized = normalize_quiz_response({"questions": [question]})

    assert normalized[0]["correct_answer"] == "A"
    assert normalized[0]["options"][3]["text"] == "Other three"
    assert normalized[0]["explanation"] is None
    assert normalized[0]["timestamp"] is None


@pytest.mark.parametrize(
    "mutation",
    [
        lambda question: question.update(options=[{"id": "A", "text": None}] * 4),
        lambda question: question.update(correct_answer="E"),
        lambda question: question.update(timestamp="not a time"),
        lambda question: question.update(timestamp="00:60"),
    ],
)
def test_quiz_parser_rejects_malformed_question_values(mutation):
    question = _valid_question()
    mutation(question)

    with pytest.raises(InvalidQuizResponseError):
        normalize_quiz_response([question])


def test_json_validation_accepts_array_inside_explanatory_text():
    assert _is_valid_json_value('Generated questions: [{"question": "What is shown?"}] End.')
    assert not _is_valid_json_value('Generated questions: [NaN]')


@pytest.mark.parametrize(
    ("model", "expected_format"),
    [
        ("openai/gpt-oss-120b", "json_schema"),
        ("custom-compatible-model", "json_object"),
    ],
)
def test_groq_quiz_generation_uses_model_compatible_format_and_validates_evidence(model, expected_format):
    service = CloudAIService()
    service.groq_accurate_model = model
    transcripts = [
        {"start_time": index * 15, "text": f"The lecture explains distinct source fact number {index}."}
        for index in range(3)
    ]
    response = _response_for(transcripts)

    def generate(_prompt, _operation, response_validator=None, **kwargs):
        assert kwargs["response_format"]["type"] == expected_format
        assert kwargs["max_output_tokens"] == (
            4_096 + 2_048 * 3 if expected_format == "json_schema" else 4_096
        )
        if expected_format == "json_schema":
            assert kwargs["response_format"]["json_schema"]["strict"] is True
        assert response_validator(json.dumps(response))
        return json.dumps(response)

    with (
        patch.object(service, "_get_groq_client", return_value=Mock()),
        patch.object(service, "_generate_json_response", side_effect=generate),
    ):
        quizzes = service.generate_quiz(transcripts, "Lecture", num_questions=3)

    assert len(quizzes) == 3
    assert all(validate_quiz_question(question) for question in quizzes)


def test_groq_quiz_request_uses_low_reasoning_and_a_sufficient_output_budget():
    service = CloudAIService()
    service.groq_accurate_model = "openai/gpt-oss-120b"
    transcripts = [
        {"start_time": index * 15, "text": f"The lecture explains distinct source fact number {index}."}
        for index in range(3)
    ]
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=json.dumps(_response_for(transcripts)))
            )
        ]
    )

    with patch.object(service, "_get_groq_client", return_value=client):
        quizzes = service.generate_quiz(transcripts, "Lecture", num_questions=3)

    request = client.chat.completions.create.call_args.kwargs
    assert len(quizzes) == 3
    assert request["max_completion_tokens"] == 10_240
    assert request["reasoning_effort"] == "low"


def test_truncated_groq_quiz_response_retries_once_at_model_limit():
    service = CloudAIService()
    service.groq_accurate_model = "openai/gpt-oss-120b"
    transcripts = [
        {"start_time": index * 15, "text": f"The lecture explains distinct source fact number {index}."}
        for index in range(5)
    ]
    truncated = GroqAPIError(
        400,
        "Quiz generation",
        model="openai/gpt-oss-120b",
        provider_message=(
            "max completion tokens reached before generating a valid document: "
            "the output was truncated to fit max_completion_tokens"
        ),
    )
    response = json.dumps(_response_for(transcripts[:3]))

    with (
        patch.object(service, "_get_groq_client", return_value=Mock()),
        patch.object(
            service,
            "_generate_json_response",
            side_effect=[truncated, response],
        ) as generate,
    ):
        quizzes = service.generate_quiz(transcripts, "Lecture", num_questions=5)

    assert len(quizzes) == 3
    assert [
        call.kwargs["max_output_tokens"]
        for call in generate.call_args_list
    ] == [14_336, GROQ_GPT_OSS_MAX_COMPLETION_TOKENS]


def test_repeated_truncation_falls_back_to_grounded_quizzes():
    service = CloudAIService()
    service.groq_accurate_model = "openai/gpt-oss-120b"
    transcripts = [
        {"start_time": index * 15, "text": f"The lecture explains distinct source fact number {index}."}
        for index in range(4)
    ]
    truncated = GroqAPIError(
        400,
        "Quiz generation",
        model="openai/gpt-oss-120b",
        provider_message="max completion tokens reached; output was truncated",
    )

    with (
        patch.object(service, "_get_groq_client", return_value=Mock()),
        patch.object(service, "_generate_json_response", side_effect=[truncated, truncated]),
    ):
        quizzes = service.generate_quiz(transcripts, "Lecture", num_questions=3)

    assert len(quizzes) == 3
    assert all(validate_quiz_question(question) for question in quizzes)
    assert all(question["source_transcript"] in " ".join(item["text"] for item in transcripts) for question in quizzes)


def test_malformed_groq_output_uses_grounded_fallback_not_fabricated_quizzes():
    service = CloudAIService()
    transcripts = [
        {"start_time": index * 15, "text": f"The lecture explains distinct source fact number {index}."}
        for index in range(4)
    ]
    with (
        patch.object(service, "_get_groq_client", return_value=Mock()),
        patch.object(service, "_generate_json_response", return_value='{"questions": [null]}'),
    ):
        quizzes = service.generate_quiz(transcripts, "Lecture", num_questions=3)

    assert len(quizzes) == 3
    assert all(question["source_transcript"] in " ".join(item["text"] for item in transcripts) for question in quizzes)
    assert all(validate_quiz_question(question) for question in quizzes)


def _make_quiz_db(frame_only=False, include_evidence=True):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    db = session_factory()
    video = Video(
        title="Quiz test lecture",
        filename="lecture.mp4",
        file_path="lecture.mp4",
        file_size=100,
        mime_type="video/mp4",
    )
    db.add(video)
    db.flush()
    if frame_only:
        for index in range(4):
            db.add(VideoFrame(
                video_id=video.id,
                frame_index=index,
                timestamp=index * 15,
                timestamp_formatted=f"00:{index * 15:02d}",
                filename=f"frame-{index}.jpg",
                file_path=f"frame-{index}.jpg",
                visual_description=f"A slide displays a distinct concept for item {index}.",
            ))
    elif include_evidence:
        for index in range(4):
            db.add(Transcript(
                video_id=video.id,
                start_time=index * 15,
                end_time=index * 15 + 10,
                text=f"The lecture explains distinct source fact number {index}.",
            ))
    db.commit()
    return db, engine, video


def test_quiz_api_rejects_empty_source_content_and_out_of_range_counts():
    db, engine, video = _make_quiz_db(include_evidence=False)
    try:
        with patch("app.api.v1.endpoints.quizzes.get_user_video_or_404", return_value=video):
            with pytest.raises(HTTPException) as no_content:
                asyncio.run(generate_video_quizzes(
                    video_id=video.id,
                    current_user=SimpleNamespace(id=1),
                    db=db,
                ))
            with pytest.raises(HTTPException) as invalid_count:
                asyncio.run(generate_video_quizzes(
                    video_id=video.id,
                    num_questions=21,
                    current_user=SimpleNamespace(id=1),
                    db=db,
                ))

        assert no_content.value.status_code == 422
        assert "no usable transcript or slide evidence" in no_content.value.detail
        assert invalid_count.value.status_code == 422
    finally:
        db.close()
        engine.dispose()


def test_quiz_api_accepts_frame_only_source_evidence():
    db, engine, video = _make_quiz_db(frame_only=True)
    generated = [
        _valid_question(
            index=index,
            timestamp=f"00:{index * 15:02d}",
            source=f"A slide displays a distinct concept for item {index}.",
        )
        for index in range(3)
    ]
    try:
        with (
            patch("app.api.v1.endpoints.quizzes.get_user_video_or_404", return_value=video),
            patch("app.api.v1.endpoints.quizzes.cloud_ai_service.generate_quiz", return_value=generated) as generate,
        ):
            result = asyncio.run(generate_video_quizzes(
                video_id=video.id,
                current_user=SimpleNamespace(id=1),
                db=db,
            ))

        assert len(result) == 3
        assert generate.call_args.kwargs["transcripts"] == []
        assert len(db.query(Quiz).filter(Quiz.video_id == video.id).all()) == 3
    finally:
        db.close()
        engine.dispose()


def test_invalid_generated_quiz_does_not_delete_existing_questions():
    db, engine, video = _make_quiz_db()
    existing = Quiz(
        video_id=video.id,
        question="Existing quiz question?",
        options=json.dumps([
            {"id": "A", "text": "One"},
            {"id": "B", "text": "Two"},
            {"id": "C", "text": "Three"},
            {"id": "D", "text": "Four"},
        ]),
        correct_answer="A",
    )
    db.add(existing)
    db.commit()
    existing_id = existing.id
    try:
        with (
            patch("app.api.v1.endpoints.quizzes.get_user_video_or_404", return_value=video),
            patch("app.api.v1.endpoints.quizzes.cloud_ai_service.generate_quiz", return_value=[{}]),
        ):
            with pytest.raises(HTTPException) as error:
                asyncio.run(generate_video_quizzes(
                    video_id=video.id,
                    current_user=SimpleNamespace(id=1),
                    db=db,
                ))

        assert error.value.status_code == 502
        saved = db.query(Quiz).filter(Quiz.video_id == video.id).all()
        assert [quiz.id for quiz in saved] == [existing_id]
    finally:
        db.close()
        engine.dispose()


def test_quiz_persistence_failure_rolls_back_replacement():
    db, engine, video = _make_quiz_db()
    existing = Quiz(
        video_id=video.id,
        question="Existing quiz question?",
        options=json.dumps([
            {"id": "A", "text": "One"},
            {"id": "B", "text": "Two"},
            {"id": "C", "text": "Three"},
            {"id": "D", "text": "Four"},
        ]),
        correct_answer="A",
    )
    db.add(existing)
    db.commit()
    existing_id = existing.id
    generated = [_valid_question(index=index) for index in range(3)]
    try:
        with (
            patch("app.api.v1.endpoints.quizzes.get_user_video_or_404", return_value=video),
            patch("app.api.v1.endpoints.quizzes.cloud_ai_service.generate_quiz", return_value=generated),
            patch.object(db, "commit", side_effect=RuntimeError("simulated persistence failure")),
        ):
            with pytest.raises(HTTPException) as error:
                asyncio.run(generate_video_quizzes(
                    video_id=video.id,
                    current_user=SimpleNamespace(id=1),
                    db=db,
                ))

        assert error.value.status_code == 500
        saved = db.query(Quiz).filter(Quiz.video_id == video.id).all()
        assert [quiz.id for quiz in saved] == [existing_id]
    finally:
        db.close()
        engine.dispose()
