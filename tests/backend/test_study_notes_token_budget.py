import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

backend_path = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_path))

from app.core.config import settings
from app.services import ai_service
from app.services.ai_service import (
    CloudAIService,
    GroqAPIError,
    _StudyNotesTokenBudget,
    _build_study_notes_prompt,
    _study_notes_token_count,
)


def _note_response(title="Core Concepts", description="Grounded lecture notes.", **fields):
    note = {
        "title": title,
        "section_key": "concepts",
        "description": description,
        "code_snippet": None,
        "code_explanation": None,
        "frame_id": None,
    }
    note.update(fields)
    return json.dumps([note])


def _disable_rate_wait(service):
    service._study_notes_token_budget = _StudyNotesTokenBudget(100_000)


def test_small_notes_generation_uses_the_same_notes_schema(monkeypatch):
    service = CloudAIService()
    _disable_rate_wait(service)
    prompts = []
    monkeypatch.setattr(service, "_get_groq_client", lambda **kwargs: object())

    def generate(prompt, operation, **kwargs):
        prompts.append(prompt)
        assert operation == "Study notes"
        assert kwargs["max_output_tokens"] == settings.STUDY_NOTES_OUTPUT_TOKEN_RESERVE
        return _note_response()

    monkeypatch.setattr(service, "_generate_json_response", generate)
    notes = service.generate_study_notes(
        [
            {"start_time": 0, "text": "Um."},
            {"start_time": 1, "text": "A stack follows last-in, first-out ordering."},
            {"start_time": 2, "text": "Thank you."},
        ],
        "Data Structures",
        video_id=11,
    )

    assert len(notes) == 1
    assert notes[0]["section_key"] == "concepts"
    assert len(prompts) == 1
    assert "Transcript: Um." not in prompts[0]
    assert "Transcript: Thank you." not in prompts[0]


def test_actual_groq_call_counts_prompt_and_completion_before_sending(caplog):
    service = CloudAIService()
    request_values = []
    response_text = _note_response()

    class Completions:
        def create(self, **kwargs):
            request_values.append(kwargs)
            return type(
                "Response",
                (),
                {
                    "choices": [
                        type(
                            "Choice",
                            (),
                            {
                                "message": type(
                                    "Message",
                                    (),
                                    {"content": response_text},
                                )(),
                            },
                        )(),
                    ],
                    "usage": None,
                    "model": kwargs["model"],
                },
            )()
    caplog.set_level("INFO", logger="app.services.ai_service")

    service.groq_api_key = "test-key-not-used"
    service._groq_client = type(
        "Client",
        (),
        {
            "chat": type(
                "Chat",
                (),
                {"completions": Completions()},
            )(),
        },
    )()

    notes = service.generate_study_notes(
        [{"start_time": 0, "text": "A stack follows last-in, first-out ordering."}],
        "Data Structures",
    )

    assert notes
    assert len(request_values) == 1
    sent_prompt = request_values[0]["messages"][0]["content"]
    sent_input_tokens = _study_notes_token_count(sent_prompt)
    completion_reserve = request_values[0]["max_completion_tokens"]
    assert sent_input_tokens <= settings.STUDY_NOTES_MAX_INPUT_TOKENS
    assert sent_input_tokens + completion_reserve <= (
        settings.STUDY_NOTES_TPM_LIMIT - settings.STUDY_NOTES_TPM_SAFETY_MARGIN
    )
    assert "Study Notes generation completed" in caplog.text
    assert "groq_requests=1" in caplog.text
    assert "video_id=None" in caplog.text


def test_large_transcript_is_chunked_without_dropping_order_or_exceeding_budget(monkeypatch):
    service = CloudAIService()
    _disable_rate_wait(service)
    prompts = []
    monkeypatch.setattr(service, "_get_groq_client", lambda **kwargs: object())

    def generate(prompt, operation, **kwargs):
        prompts.append(prompt)
        match = re.search(r"Transcript: Topic (\d{4})", prompt)
        title = f"Topic {match.group(1)}" if match else "Final Topic"
        return _note_response(title, f"Notes for {title}.")

    monkeypatch.setattr(service, "_generate_json_response", generate)
    transcripts = [
        {
            "start_time": index,
            "text": f"Topic {index:04d} explains an important process. "
            + ("This detail describes its purpose and technical behavior. " * 18),
        }
        for index in range(260)
    ]
    transcripts.append({
        "start_time": 261,
        "text": "Final lecture marker preserved at the end of the source.",
    })

    notes = service.generate_study_notes(transcripts, "Long Lecture", video_id=12)
    max_input = min(
        settings.STUDY_NOTES_MAX_INPUT_TOKENS,
        settings.STUDY_NOTES_TPM_LIMIT
        - settings.STUDY_NOTES_TPM_SAFETY_MARGIN
        - settings.STUDY_NOTES_OUTPUT_TOKEN_RESERVE,
    )

    assert len(prompts) > 1
    assert all(_study_notes_token_count(prompt) <= max_input for prompt in prompts)
    assert all(
        _study_notes_token_count(prompt) + settings.STUDY_NOTES_OUTPUT_TOKEN_RESERVE
        <= settings.STUDY_NOTES_TPM_LIMIT - settings.STUDY_NOTES_TPM_SAFETY_MARGIN
        for prompt in prompts
    )
    assert "Final lecture marker preserved" in prompts[-1]
    assert [int(note["title"].split()[-1]) for note in notes] == sorted(
        int(note["title"].split()[-1]) for note in notes
    )


def test_ocr_and_technical_evidence_are_preserved_and_duplicate_inputs_removed(monkeypatch):
    service = CloudAIService()
    _disable_rate_wait(service)
    prompts = []
    monkeypatch.setattr(service, "_get_groq_client", lambda **kwargs: object())
    frame_text = "OCR_BEGIN " + "The equation x = y + 2 shows the relation. " * 350 + "OCR_END"
    frame = {
        "id": 41,
        "timestamp": 10,
        "visual_description": "A circuit architecture diagram with connected stages.",
        "ocr_text": frame_text,
    }
    frames = [frame, {**frame, "id": 42, "timestamp": 20}]
    transcript = "The code example uses malloc() to allocate memory and free() to release it."
    transcripts = [
        {"start_time": 0, "text": transcript},
        {"start_time": 1, "text": transcript},
    ]

    def generate(prompt, operation, **kwargs):
        prompts.append(prompt)
        return _note_response()

    monkeypatch.setattr(service, "_generate_json_response", generate)
    notes = service.generate_study_notes(
        transcripts,
        "Memory Management",
        frames,
        video_id=13,
    )

    all_prompts = "\n".join(prompts)
    assert notes
    assert all_prompts.count(transcript) == 1
    assert all_prompts.count("OCR_BEGIN") == 1
    assert "OCR_END" in all_prompts
    assert "malloc()" in all_prompts and "free()" in all_prompts
    assert "Frame #41" in all_prompts
    assert "Frame #42" not in all_prompts
    assert all(_study_notes_token_count(prompt) <= settings.STUDY_NOTES_MAX_INPUT_TOKENS for prompt in prompts)


def test_tpm_rejection_rechunks_instead_of_retrying_the_same_prompt(monkeypatch):
    service = CloudAIService()
    _disable_rate_wait(service)
    prompts = []
    monkeypatch.setattr(service, "_get_groq_client", lambda **kwargs: object())
    initial_rejection = GroqAPIError(
        429,
        "Study notes",
        model="openai/gpt-oss-120b",
        provider_message=(
            "Request too large for model openai/gpt-oss-120b. "
            "TPM Limit: 8000, Requested: 10431."
        ),
    )

    def generate(prompt, operation, **kwargs):
        prompts.append(prompt)
        if len(prompts) == 1:
            raise initial_rejection
        return _note_response()

    monkeypatch.setattr(service, "_generate_json_response", generate)
    transcripts = [
        {
            "start_time": index,
            "text": f"Topic {index} explains a distinct concept. "
            + ("Each step preserves its important supporting detail. " * 8),
        }
        for index in range(100)
    ]

    notes = service.generate_study_notes(transcripts, "TPM Repacking", video_id=14)

    assert notes
    assert len(prompts) >= 3
    assert prompts[0] != prompts[1]
    assert initial_rejection.status_code == 429


def test_tpm_errors_are_not_retried_identically_and_temporary_429_is_retried(monkeypatch):
    service = CloudAIService()
    tpm_calls = []
    tpm_error = Exception(
        "Request too large for model. TPM Limit: 8000, Requested: 10431."
    )

    def fail_tpm():
        tpm_calls.append(1)
        raise tpm_error

    with pytest.raises(GroqAPIError) as caught:
        service._call_groq_with_retry("Study notes", "model", fail_tpm)
    assert caught.value.status_code == 429
    assert len(tpm_calls) == 1

    retry_calls = []
    monkeypatch.setattr(ai_service, "GROQ_RETRY_BASE_SECONDS", 0.001)
    monkeypatch.setattr(ai_service.random, "uniform", lambda low, high: low)

    def temporary_failure_once():
        retry_calls.append(1)
        if len(retry_calls) == 1:
            raise Exception("429 temporary rate limit")
        return "ok"

    diagnostics = {"requests": 0, "retries": 0}
    assert service._call_groq_with_retry(
        "Study notes",
        "model",
        temporary_failure_once,
        diagnostics=diagnostics,
    ) == "ok"
    assert len(retry_calls) == 2
    assert diagnostics["requests"] == 2
    assert diagnostics["retries"] == 1


def test_partial_chunk_failure_raises_instead_of_returning_partial_notes(monkeypatch):
    service = CloudAIService()
    _disable_rate_wait(service)
    monkeypatch.setattr(service, "_get_groq_client", lambda **kwargs: object())
    base_tokens = _study_notes_token_count(_build_study_notes_prompt("Partial Failure", []))
    monkeypatch.setattr(settings, "STUDY_NOTES_MAX_INPUT_TOKENS", base_tokens + 30)
    calls = []

    def generate(prompt, operation, **kwargs):
        calls.append(prompt)
        if len(calls) == 2:
            raise GroqAPIError(
                503,
                "Study notes",
                model="openai/gpt-oss-120b",
                provider_message="Service temporarily unavailable",
            )
        return _note_response()

    monkeypatch.setattr(service, "_generate_json_response", generate)
    transcripts = [
        {"start_time": index, "text": f"Concept {index} explains a useful technical idea."}
        for index in range(20)
    ]

    with pytest.raises(GroqAPIError):
        service.generate_study_notes(transcripts, "Partial Failure", video_id=15)
    assert len(calls) >= 2


def test_simultaneous_requests_for_the_same_video_are_serialized(monkeypatch):
    service = CloudAIService()
    _disable_rate_wait(service)
    active = 0
    maximum_active = 0
    state_lock = threading.Lock()
    monkeypatch.setattr(service, "_get_groq_client", lambda **kwargs: object())

    def generate(prompt, operation, **kwargs):
        nonlocal active, maximum_active
        with state_lock:
            active += 1
            maximum_active = max(maximum_active, active)
        time.sleep(0.02)
        with state_lock:
            active -= 1
        return _note_response()

    monkeypatch.setattr(service, "_generate_json_response", generate)
    transcript = [{"start_time": 0, "text": "A simple concept with a clear explanation."}]

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda _: service.generate_study_notes(
                transcript,
                "Concurrency",
                video_id=16,
            ),
            range(2),
        ))

    assert all(results)
    assert maximum_active == 1


def test_rolling_tpm_budget_waits_until_reserved_tokens_expire():
    clock_value = [0.0]
    sleeps = []

    def clock():
        return clock_value[0]

    def sleep(duration):
        sleeps.append(duration)
        clock_value[0] += duration

    budget = _StudyNotesTokenBudget(
        100,
        window_seconds=60,
        clock=clock,
        sleep=sleep,
    )
    budget.reserve(80)
    second_reservation = budget.reserve(30)

    assert sleeps and clock_value[0] >= 60
    budget.release(second_reservation)
