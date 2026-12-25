"""
End-to-End Direct Test for POST /api/chat & RAG Endpoints
"""
import asyncio
import json
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from fastapi import HTTPException
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).parent))

from app.db.session import SessionLocal
from app.core.config import BASE_DIR, Settings
from app.models.models import Conversation, Message, Video, User
from app.api.endpoints import (
    _is_quiz_generation_request,
    _load_recent_conversation_context,
    chat,
    get_video_chunks,
)
from app.schemas.schemas import ChatRequest
from app.services.ai_service import (
    CloudAIService,
    GroqAPIError,
    QuestionInterpretation,
    _is_valid_rag_answer,
    _is_valid_rag_evidence_verification,
    _question_format_instruction,
    _sample_evenly_spaced,
    _stable_evidence_source_id,
    question_requests_visual_evidence,
)
from app.services.embedding_service import EMBEDDING_DIMENSION, serialize_embedding
from app.services.rag_service import RAGService


def _vector(vector):
    return list(vector) + [0.0] * (EMBEDDING_DIMENSION - len(vector))


def _stored_embedding(vector, text):
    return serialize_embedding(_vector(vector), text)


def _quiz_response(items):
    return json.dumps({
        "questions": [
            {
                "question": f"What does source excerpt {index} state?",
                "options": [
                    {"id": "A", "text": "The answer from the source"},
                    {"id": "B", "text": "A different source statement"},
                    {"id": "C", "text": "Another distinct statement"},
                    {"id": "D", "text": "A final distinct statement"},
                ],
                "correct_answer": "A",
                "explanation": "The quoted lecture evidence supports this answer.",
                "timestamp": item["timestamp"],
                "source_transcript": item["text"],
                "question_type": "conceptual",
            }
            for index, item in enumerate(items)
        ]
    })


class RAGGenerationContractTests(unittest.TestCase):
    def test_empty_rag_diagnostics_keep_the_selected_video_id(self):
        service = CloudAIService()

        with self.assertLogs("app.services.ai_service", level="WARNING") as logs:
            result = service.generate_rag_answer(
                question="What does the lecture explain?",
                video_title="Lecture",
                evidence_chunks=[],
                video_id=77,
            )

        self.assertFalse(result["found_in_lecture"])
        self.assertIn("video_id=77", "\n".join(logs.output))
        self.assertNotIn("video_id=None", "\n".join(logs.output))

    def test_interpretation_fallback_is_marked_without_logging_question_content(self):
        service = CloudAIService()
        service.groq_api_key = ""
        question = "Which private concept did the instructor mention?"

        with self.assertLogs("app.services.ai_service", level="INFO") as logs:
            interpretation = service.interpret_question(question)

        self.assertTrue(interpretation.fallback_used)
        self.assertEqual(interpretation.fallback_reason, "groq_not_configured")
        self.assertIn("fallback_used=true reason=groq_not_configured", "\n".join(logs.output))
        self.assertNotIn(question, "\n".join(logs.output))

    def test_rag_generation_validators_accept_expected_json_and_reject_malformed_shapes(self):
        verification = {
            "part_coverage": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "missing_information": [],
                }
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "The lecture defines recursion.",
                    "source_id": "segment_1",
                    "quote": "Recursion is a function calling itself.",
                }
            ],
        }
        answer = {
            "evidence_status": "supported",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "answer": "Recursion is a function calling itself.",
                    "supporting_evidence": [
                        "Recursion is a function calling itself."
                    ],
                }
            ],
            "explanation": "Based on the lecture excerpt.",
            "visual_explanation": None,
        }

        self.assertTrue(_is_valid_rag_evidence_verification(json.dumps(verification)))
        self.assertTrue(_is_valid_rag_answer(json.dumps(answer)))

        missing_coverage = dict(verification)
        missing_coverage.pop("supported_points")
        malformed_answer = dict(answer)
        malformed_answer["part_answers"] = [{"part_index": 1, "answer": "unverified"}]
        missing_citation_metadata = json.loads(json.dumps(answer))
        missing_citation_metadata["part_answers"][0].pop("supporting_evidence")
        self.assertFalse(_is_valid_rag_evidence_verification(json.dumps(missing_coverage)))
        self.assertFalse(_is_valid_rag_answer(json.dumps(malformed_answer)))
        self.assertTrue(_is_valid_rag_answer(json.dumps(missing_citation_metadata)))
        self.assertFalse(
            _is_valid_rag_evidence_verification(
                json.dumps(
                    {
                        "part_coverage": [
                            {
                                "part_index": 1,
                                "status": [],
                                "missing_information": [],
                            }
                        ],
                        "supported_points": [],
                    }
                )
            )
        )


class ContextualQuestionUnderstandingTests(unittest.TestCase):
    def test_visual_retrieval_only_triggers_for_visual_questions(self):
        self.assertTrue(
            question_requests_visual_evidence(
                "What does the slide show?",
                "What does the slide show?",
            )
        )
        self.assertTrue(question_requests_visual_evidence("Read the text displayed here."))
        self.assertFalse(question_requests_visual_evidence("Why did the team change its approach?"))
        self.assertFalse(question_requests_visual_evidence("How is memory allocated?"))

    def test_generation_samples_frames_across_the_full_video(self):
        frames = [{"id": frame_id} for frame_id in range(100)]

        sampled = _sample_evenly_spaced(frames, limit=10)

        self.assertEqual(len(sampled), 10)
        self.assertEqual(sampled[0]["id"], 0)
        self.assertEqual(sampled[-1]["id"], 99)
        self.assertEqual(
            [frame["id"] for frame in sampled],
            sorted({frame["id"] for frame in sampled}),
        )

    def test_notes_and_quiz_prompts_limit_frames_and_cover_video_span(self):
        service = CloudAIService()
        transcripts = [{"start_time": 0, "text": "Lecture content"}]
        frames = [
            {
                "id": frame_id,
                "timestamp_formatted": f"{frame_id // 60:02d}:{frame_id % 60:02d}",
                "visual_description": f"Educational formula slide {frame_id}",
                "ocr_text": f"Formula: x = {frame_id} + 1",
            }
            for frame_id in range(100)
        ]

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps([{
                        "title": "Core Concepts",
                        "section_key": "concepts",
                        "description": "The lecture explains its main ideas.",
                    }]),
                    _quiz_response([
                        {"timestamp": "00:00", "text": "Lecture content"},
                        {"timestamp": "00:00", "text": "Lecture content"},
                        {"timestamp": "00:00", "text": "Lecture content"},
                    ]),
                ],
            ) as generate,
        ):
            notes = service.generate_study_notes(transcripts, "Lecture", frames)
            quizzes = service.generate_quiz(
                transcripts,
                "Lecture",
                num_questions=3,
                frames=frames,
            )

        self.assertEqual(len(notes), 1)
        self.assertEqual(len(quizzes), 3)
        notes_prompt, quiz_prompt = [call.args[0] for call in generate.call_args_list]
        note_frame_lines = [
            line for line in notes_prompt.splitlines()
            if line.startswith("Frame #")
        ]
        quiz_frame_lines = [
            line for line in quiz_prompt.split("LECTURE SLIDES / FRAMES:\n", 1)[1].splitlines()
            if "Slide evidence:" in line
        ]
        self.assertEqual(len(note_frame_lines), 10)
        self.assertEqual(len(quiz_frame_lines), 10)
        self.assertIn("Frame #0:", note_frame_lines[0])
        self.assertIn("Frame #99:", note_frame_lines[-1])
        self.assertFalse(any(" at [" in line for line in notes_prompt.splitlines()))
        self.assertIn("Visible text (OCR): Formula: x = 0 + 1", notes_prompt)
        self.assertIn("Do not include video timestamps", notes_prompt)
        self.assertIn("Ignore decorative images", notes_prompt)
        self.assertIn("Preserve exact syntax, indentation, and line order", notes_prompt)
        self.assertIn("Return only the sections that contain useful content", notes_prompt)
        self.assertIn("Slide evidence: Educational formula slide 0", quiz_frame_lines[0])
        self.assertIn("Slide evidence: Educational formula slide 99", quiz_frame_lines[-1])

    def test_study_notes_omit_empty_optional_sections_and_strip_timestamps(self):
        service = CloudAIService()
        notes = service._normalize_study_notes(
            [
                {
                    "title": "Introduction [00:30]",
                    "section_key": "introduction",
                    "description": "The lesson introduces the topic at [00:45].",
                },
                {
                    "title": "Code",
                    "section_key": "code",
                    "description": "Demonstrates a function.",
                    "code_snippet": "def add(a, b):\n    return a + b",
                    "code_explanation": "Returns the sum. [01:20]",
                },
                {
                    "title": "Empty Code",
                    "section_key": "code",
                    "description": "No useful example was shown.",
                    "code_snippet": None,
                },
                {
                    "title": "Unverified Diagram",
                    "section_key": "diagrams",
                    "description": "A useful-looking diagram.",
                    "frame_id": 99,
                },
                {
                    "title": "Architecture",
                    "section_key": "diagrams",
                    "description": "A workflow connecting the lecture components.",
                    "frame_id": 7,
                },
            ],
            {7},
        )

        self.assertEqual(
            [note["section_key"] for note in notes],
            ["introduction", "code", "code", "diagrams"],
        )
        self.assertNotIn("00:", notes[0]["title"] + notes[0]["description"])
        self.assertEqual(notes[1]["code_snippet"], "def add(a, b):\n    return a + b")
        self.assertNotIn("01:20", notes[1]["code_explanation"])
        self.assertEqual(notes[3]["frame_id"], 7)

    def test_study_notes_generation_failure_does_not_fabricate_notes(self):
        service = CloudAIService()
        transcript = [{
            "timestamp_formatted": "00:30 – 00:45",
            "text": "An integer is a whole number without a fractional part. For example, 8 is an integer.",
        }]

        with patch.object(service, "_get_groq_client", side_effect=RuntimeError("not configured")):
            with self.assertRaises(RuntimeError):
                service.generate_study_notes(transcript, "Integer Basics")

    def test_quiz_prompt_stays_within_budget_for_long_transcripts_and_frames(self):
        service = CloudAIService()
        transcripts = [
            {
                "start_time": index,
                "text": f"transcript_segment_{index:04d} " + ("lecture fact " * 45),
            }
            for index in range(500)
        ]
        frames = [
            {
                "id": index,
                "timestamp_formatted": f"{index // 60:02d}:{index % 60:02d}",
                "visual_description": f"frame_segment_{index:03d} " + ("visual fact " * 40),
            }
            for index in range(100)
        ]

        with (
            patch.object(service, "_get_groq_client", return_value=Mock()),
            patch.object(
                service,
                "_generate_json_response",
                return_value=_quiz_response([
                    {
                        "timestamp": "00:00",
                        "text": "transcript_segment_0000 " + ("lecture fact " * 45),
                    },
                    {
                        "timestamp": "01:40",
                        "text": "transcript_segment_0100 " + ("lecture fact " * 45),
                    },
                    {
                        "timestamp": "08:19",
                        "text": "transcript_segment_0499 " + ("lecture fact " * 45),
                    },
                ]),
            ) as generate,
        ):
            quizzes = service.generate_quiz(
                transcripts,
                "Long lecture",
                num_questions=3,
                frames=frames,
            )

        self.assertEqual(len(quizzes), 3)
        prompt = generate.call_args.args[0]
        self.assertLessEqual(len(prompt), 10_000)
        self.assertIn("transcript_segment_0000", prompt)
        self.assertIn("transcript_segment_0499", prompt)
        self.assertIn("LECTURE SLIDES / FRAMES:", prompt)
        self.assertIn("frame_segment_", prompt)

    def test_json_generation_reuses_the_last_successful_model(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        service.groq_model = "test-model"
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
        )

        with (
            patch("groq.Groq", return_value=client) as client_factory,
        ):
            first_response = service._generate_json_response(
                "prompt",
                "test",
                response_validator=lambda text: text == '{"ok": true}',
            )
            second_response = service._generate_json_response(
                "prompt",
                "test",
                response_validator=lambda text: text == '{"ok": true}',
            )

        self.assertEqual(first_response, '{"ok": true}')
        self.assertEqual(second_response, '{"ok": true}')
        client_factory.assert_called_once_with(api_key="test-groq-key")
        client.chat.completions.create.assert_called_once_with(
            model="test-model",
            messages=[{"role": "user", "content": "prompt"}],
            response_format={"type": "json_object"},
            max_completion_tokens=1024,
        )

    def test_identical_concurrent_generation_requests_share_one_api_call(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        entered_api = threading.Event()
        release_api = threading.Event()

        def generate_response(**_kwargs):
            entered_api.set()
            release_api.wait(timeout=2)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content='{"answer":"ok"}'))
                ]
            )

        client.chat.completions.create.side_effect = generate_response
        with patch("groq.Groq", return_value=client):
            with ThreadPoolExecutor(max_workers=2) as executor:
                first = executor.submit(
                    service._generate_json_response,
                    "same prompt",
                    "RAG answer",
                )
                self.assertTrue(entered_api.wait(timeout=2))
                second = executor.submit(
                    service._generate_json_response,
                    "same prompt",
                    "RAG answer",
                )
                time.sleep(0.05)
                release_api.set()
                self.assertEqual(first.result(timeout=2), '{"answer":"ok"}')
                self.assertEqual(second.result(timeout=2), '{"answer":"ok"}')

        client.chat.completions.create.assert_called_once()

    def test_generation_sets_output_limit_and_logs_groq_usage(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        service.groq_accurate_model = "llama-test"
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))],
            usage=SimpleNamespace(
                prompt_tokens=120,
                completion_tokens=35,
                prompt_tokens_details=SimpleNamespace(cached_tokens=12),
            ),
            model="llama-test",
        )
        with (
            patch("groq.Groq", return_value=client),
            self.assertLogs("app.services.ai_service", level="INFO") as logs,
        ):
            service._generate_json_response("prompt", "RAG answer")

        request = client.chat.completions.create.call_args.kwargs
        self.assertEqual(request["max_completion_tokens"], 1200)
        self.assertEqual(request["response_format"], {"type": "json_object"})
        usage_log = next(message for message in logs.output if "Groq usage" in message)
        self.assertIn("model=llama-test", usage_log)
        self.assertIn("input_tokens=120", usage_log)
        self.assertIn("output_tokens=35", usage_log)
        self.assertIn("cached_tokens=12", usage_log)
        self.assertIn("latency_ms=", usage_log)

    def test_rate_limit_retries_are_bounded_and_exponential(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        rate_limit = RuntimeError("quota exceeded")
        rate_limit.status_code = 429
        client.chat.completions.create.side_effect = [
            rate_limit,
            rate_limit,
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
            ),
        ]
        with (
            patch("groq.Groq", return_value=client),
            patch("app.services.ai_service.time.sleep") as sleep,
        ):
            response = service._generate_json_response("prompt", "RAG answer")

        self.assertEqual(response, '{"ok": true}')
        self.assertEqual(client.chat.completions.create.call_count, 3)
        delays = [call.args[0] for call in sleep.call_args_list]
        self.assertEqual(len(delays), 2)
        self.assertGreaterEqual(delays[0], 0.5)
        self.assertLessEqual(delays[0], 1.0)
        self.assertGreaterEqual(delays[1], 1.0)
        self.assertLessEqual(delays[1], 2.0)

    def test_service_unavailable_retries_then_raises_503(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        unavailable = RuntimeError("service unavailable")
        unavailable.status_code = 503
        client.chat.completions.create.side_effect = [unavailable, unavailable, unavailable]
        with (
            patch("groq.Groq", return_value=client),
            patch("app.services.ai_service.time.sleep"),
        ):
            with self.assertRaises(GroqAPIError) as error:
                service._generate_json_response("prompt", "RAG answer")

        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("temporarily unavailable", str(error.exception))
        self.assertEqual(client.chat.completions.create.call_count, 3)

    def test_not_found_model_raises_without_falling_back_to_another_provider(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        not_found = RuntimeError("model not found")
        not_found.status_code = 404
        client.chat.completions.create.side_effect = not_found
        with (
            patch("groq.Groq", return_value=client),
            patch("app.services.ai_service.time.sleep") as sleep,
        ):
            with self.assertRaises(GroqAPIError) as error:
                service._generate_json_response("prompt", "RAG answer")

        self.assertEqual(error.exception.status_code, 404)
        self.assertIn("GROQ_MODEL", str(error.exception))
        client.chat.completions.create.assert_called_once()
        sleep.assert_not_called()

    def test_unauthorized_groq_key_is_reported_without_retries(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        unauthorized = RuntimeError("unauthorized")
        unauthorized.status_code = 401
        client.chat.completions.create.side_effect = unauthorized
        with (
            patch("groq.Groq", return_value=client),
            patch("app.services.ai_service.time.sleep") as sleep,
        ):
            with self.assertRaises(GroqAPIError) as error:
                service._generate_json_response("prompt", "RAG answer")

        self.assertEqual(error.exception.status_code, 401)
        self.assertIn("GROQ_API_KEY", str(error.exception))
        client.chat.completions.create.assert_called_once()
        sleep.assert_not_called()

    def test_groq_request_logs_provider_cause_without_logging_api_key(self):
        service = CloudAIService()
        service.groq_api_key = "private-test-api-key"
        client = Mock()
        provider_error = RuntimeError("invalid response_format for this request")
        provider_error.body = {
            "error": {
                "message": (
                    "invalid response_format; api_key=private-test-api-key "
                    "access_token=private-user-token"
                )
            }
        }
        provider_error.status_code = 400
        client.chat.completions.create.side_effect = provider_error

        with (
            patch("groq.Groq", return_value=client),
            self.assertLogs("app.services.ai_service", level="WARNING") as logs,
        ):
            with self.assertRaises(GroqAPIError):
                service._generate_json_response("prompt", "RAG answer")

        log_output = "\n".join(logs.output)
        self.assertIn("status_code=400", log_output)
        self.assertIn("invalid response_format", log_output)
        self.assertNotIn("private-test-api-key", log_output)
        self.assertNotIn("private-user-token", log_output)

    def test_groq_json_validation_failure_falls_back_to_text_mode_once(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        invalid_json = RuntimeError(
            "Failed to validate JSON. Please adjust your prompt."
        )
        invalid_json.status_code = 400
        invalid_json.body = {
            "error": {
                "message": "Failed to validate JSON. Please adjust your prompt."
            }
        }
        client.chat.completions.create.side_effect = [
            invalid_json,
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
            ),
        ]

        with (
            patch("groq.Groq", return_value=client),
            patch("app.services.ai_service.time.sleep") as sleep,
            self.assertLogs("app.services.ai_service", level="INFO") as logs,
        ):
            response = service._generate_json_response(
                "prompt",
                "RAG answer grounding verification",
            )

        self.assertEqual(response, '{"ok": true}')
        self.assertEqual(client.chat.completions.create.call_count, 2)
        first_request, fallback_request = client.chat.completions.create.call_args_list
        self.assertIn("response_format", first_request.kwargs)
        self.assertNotIn("response_format", fallback_request.kwargs)
        self.assertIn(
            "Do not include markdown fences",
            fallback_request.kwargs["messages"][0]["content"],
        )
        sleep.assert_not_called()
        log_output = "\n".join(logs.output)
        self.assertIn("retrying text-mode JSON", log_output)
        self.assertIn("text_mode_fallback_used=True", log_output)
        self.assertIn("accepted=True", log_output)

    def test_groq_json_generation_failure_uses_safe_text_mode_fallback(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        invalid_json = RuntimeError(
            "Failed to generate JSON. Please adjust your prompt."
        )
        invalid_json.status_code = 400
        invalid_json.body = {
            "error": {
                "message": "Failed to generate JSON. Please adjust your prompt.",
                "failed_generation": "sensitive generated content",
            }
        }
        client.chat.completions.create.side_effect = [
            invalid_json,
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
            ),
        ]

        with (
            patch("groq.Groq", return_value=client),
            patch("app.services.ai_service.time.sleep") as sleep,
            self.assertLogs("app.services.ai_service", level="INFO") as logs,
        ):
            response = service._generate_json_response(
                "prompt",
                "RAG answer",
            )

        self.assertEqual(response, '{"ok": true}')
        self.assertEqual(client.chat.completions.create.call_count, 2)
        first_request, fallback_request = client.chat.completions.create.call_args_list
        self.assertEqual(
            first_request.kwargs["response_format"],
            {"type": "json_object"},
        )
        self.assertNotIn("response_format", fallback_request.kwargs)
        sleep.assert_not_called()
        self.assertIn("retrying text-mode JSON", "\n".join(logs.output))
        self.assertNotIn("sensitive generated content", "\n".join(logs.output))

    def test_generation_requires_groq_key_without_loading_a_provider(self):
        service = CloudAIService()
        service.groq_api_key = ""
        with patch("groq.Groq") as groq_factory:
            with self.assertRaises(GroqAPIError) as error:
                service._generate_json_response("prompt", "RAG answer")

        self.assertIn("GROQ_API_KEY", str(error.exception))
        groq_factory.assert_not_called()

    def test_backend_dotenv_path_is_independent_of_process_working_directory(self):
        env_file = Path(Settings.model_config["env_file"])

        self.assertTrue(env_file.is_absolute())
        self.assertEqual(env_file, BASE_DIR / ".env")

    def test_blank_process_key_uses_configured_backend_key(self):
        with (
            patch.dict("os.environ", {"GROQ_API_KEY": ""}),
            patch("app.services.ai_service.settings.GROQ_API_KEY", "settings-test-key"),
        ):
            service = CloudAIService()

        self.assertEqual(service.groq_api_key, "settings-test-key")

    def test_groq_client_missing_key_reports_safe_configuration_reason(self):
        service = CloudAIService()
        service.groq_api_key = ""

        with self.assertRaises(GroqAPIError) as error:
            service._get_groq_client(
                operation="Question interpretation",
                model="fast-test-model",
            )

        self.assertEqual(error.exception.operation, "Question interpretation")
        self.assertEqual(error.exception.model, "fast-test-model")
        self.assertIn("GROQ_API_KEY is empty", error.exception.provider_message)

    def test_groq_client_initialization_error_is_sanitized_and_preserved(self):
        service = CloudAIService()
        service.groq_api_key = "private-test-api-key"
        provider_error = ValueError(
            "Invalid api_key=private-test-api-key password=private-password"
        )

        with (
            patch("groq.Groq", side_effect=provider_error),
            self.assertLogs("app.services.ai_service", level="ERROR") as logs,
        ):
            with self.assertRaises(GroqAPIError) as error:
                service._get_groq_client(
                    operation="Question interpretation",
                    model="fast-test-model",
                )

        log_output = "\n".join(logs.output)
        self.assertEqual(error.exception.__cause__, provider_error)
        self.assertEqual(error.exception.model, "fast-test-model")
        self.assertIn("ValueError", log_output)
        self.assertNotIn("private-test-api-key", log_output)
        self.assertNotIn("private-password", log_output)

    def test_groq_transitive_import_failure_logs_missing_module_safely(self):
        service = CloudAIService()
        service.groq_api_key = "private-test-api-key"
        import_error = ModuleNotFoundError(
            "No module named 'groq_dependency'; api_key=private-test-api-key",
            name="groq_dependency",
        )
        original_import = __import__

        def fail_groq_sdk_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "groq" and "Groq" in fromlist:
                raise import_error
            return original_import(name, globals, locals, fromlist, level)

        with (
            patch("builtins.__import__", side_effect=fail_groq_sdk_import),
            self.assertLogs("app.services.ai_service", level="ERROR") as logs,
        ):
            with self.assertRaises(GroqAPIError) as error:
                service._get_groq_client(
                    operation="Question interpretation",
                    model="fast-test-model",
                )

        log_output = "\n".join(logs.output)
        self.assertIn("missing_module=groq_dependency", log_output)
        self.assertIn("exception_class=ModuleNotFoundError", log_output)
        self.assertIn(sys.executable, log_output)
        self.assertIn("groq_dependency", error.exception.provider_message)
        self.assertNotIn("private-test-api-key", log_output)
        self.assertNotIn("private-test-api-key", error.exception.provider_message)
        self.assertEqual(error.exception.__cause__, import_error)

    def test_groq_model_and_key_can_be_overridden_by_environment(self):
        with patch.dict(
            "os.environ",
            {
                "GROQ_API_KEY": "environment-groq-key",
                "GROQ_MODEL": "openai/gpt-oss-20b",
                "GROQ_FAST_MODEL": "fast-test-model",
                "GROQ_ACCURATE_MODEL": "accurate-test-model",
            },
        ):
            service = CloudAIService()

        self.assertEqual(service.groq_api_key, "environment-groq-key")
        self.assertEqual(service.groq_model, "openai/gpt-oss-20b")
        self.assertEqual(service.groq_fast_model, "fast-test-model")
        self.assertEqual(service.groq_accurate_model, "accurate-test-model")

    def test_groq_model_selection_routes_known_and_unknown_operations(self):
        service = CloudAIService()
        service.groq_model = "default-model"
        service.groq_fast_model = "fast-model"
        service.groq_accurate_model = "accurate-model"

        expected_models = {
            "Question interpretation": "fast-model",
            "RAG evidence verification": "accurate-model",
            "RAG answer": "accurate-model",
            "RAG answer grounding verification": "fast-model",
            "Study notes": "accurate-model",
            "Quiz generation": "accurate-model",
            "Unknown operation": "default-model",
        }
        for operation, expected_model in expected_models.items():
            with self.subTest(operation=operation):
                self.assertEqual(service._select_groq_model(operation), expected_model)

    def test_generation_uses_selected_model_and_separates_cache_by_model(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        service.groq_model = "default-model"
        service.groq_accurate_model = "accurate-model-v1"
        client = Mock()
        client.chat.completions.create.side_effect = [
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
            ),
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
            ),
        ]

        with patch("groq.Groq", return_value=client):
            first = service._generate_json_response("same prompt", "RAG answer")
            service.groq_accurate_model = "accurate-model-v2"
            second = service._generate_json_response("same prompt", "RAG answer")

        self.assertEqual(first, '{"ok": true}')
        self.assertEqual(second, '{"ok": true}')
        self.assertEqual(
            [
                call.kwargs["model"]
                for call in client.chat.completions.create.call_args_list
            ],
            ["accurate-model-v1", "accurate-model-v2"],
        )

    def test_notes_and_quiz_propagate_groq_errors_instead_of_local_fallbacks(self):
        service = CloudAIService()
        transcript = [{"start_time": 0, "text": "Lecture content"}]

        with (
            patch.object(service, "_get_groq_client", return_value=Mock()),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=GroqAPIError(401, "Study notes"),
            ),
        ):
            with self.assertRaises(GroqAPIError):
                service.generate_study_notes(transcript, "Lecture")

        with (
            patch.object(service, "_get_groq_client", return_value=Mock()),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=GroqAPIError(401, "Quiz generation"),
            ),
        ):
            with self.assertRaises(GroqAPIError):
                service.generate_quiz(transcript, "Lecture", num_questions=3)

    def test_chat_waits_for_transcript_processing_to_finish(self):
        video = SimpleNamespace(
            id=8,
            title="Machine Learning",
            transcript_status="processing",
        )
        request = ChatRequest(
            video_id=8,
            question="Summarize this video",
            show_visual_evidence=False,
        )

        with patch(
            "app.api.v1.endpoints.chat.get_user_video_or_404",
            return_value=video,
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    chat(
                        request=request,
                        db=Mock(),
                        current_user=SimpleNamespace(id=5),
                    )
                )

        self.assertEqual(error.exception.status_code, 409)
        self.assertIn("still being processed", error.exception.detail)

    def test_chat_routes_video_question_generation_to_existing_quiz_feature(self):
        question = "Generate questions from this video."
        video = SimpleNamespace(
            id=8,
            title="Machine Learning",
            transcript_status="ready",
        )
        user = SimpleNamespace(id=5)
        db = Mock()
        quiz_items = [
            SimpleNamespace(
                question="Which method reduces overfitting?",
                options=json.dumps([
                    {"id": "A", "text": "Regularization"},
                    {"id": "B", "text": "Normalization"},
                    {"id": "C", "text": "Tokenization"},
                    {"id": "D", "text": "Compilation"},
                ]),
                correct_answer="A",
            )
        ]
        request = ChatRequest(video_id=8, question=question)

        with (
            patch("app.api.v1.endpoints.chat.get_user_video_or_404", return_value=video),
            patch(
                "app.api.v1.endpoints.chat.generate_video_quizzes",
                new_callable=AsyncMock,
                return_value=quiz_items,
            ) as generate_quizzes,
            patch(
                "app.api.v1.endpoints.chat._persist_chat_exchange",
                return_value=(
                    SimpleNamespace(id=12),
                    SimpleNamespace(id=34),
                ),
            ) as persist_exchange,
            patch("app.api.v1.endpoints.chat.cloud_ai_service.interpret_question") as interpret,
            patch("app.api.v1.endpoints.chat.rag_service.retrieve_question_chunks") as retrieve,
        ):
            response = asyncio.run(chat(request=request, db=db, current_user=user))

        self.assertTrue(_is_quiz_generation_request(question))
        self.assertFalse(_is_quiz_generation_request(
            "How can I generate questions from a video?"
        ))
        generate_quizzes.assert_awaited_once_with(
            video_id=8,
            current_user=user,
            db=db,
        )
        interpret.assert_not_called()
        retrieve.assert_not_called()
        self.assertTrue(response.found_in_lecture)
        self.assertIn("Which method reduces overfitting?", response.answer)
        self.assertIn("A. Regularization", response.answer)
        self.assertNotIn("Correct answer:", response.answer)
        self.assertEqual(response.conversation_id, 12)
        self.assertEqual(response.message_id, 34)
        self.assertEqual(
            persist_exchange.call_args.kwargs["ai_result"]["found_in_lecture"],
            True,
        )

    def test_chat_returns_http_success_shape_with_false_found_when_answer_is_refused(self):
        video = SimpleNamespace(
            id=8,
            title="Machine Learning",
            transcript_status="ready",
        )
        user = SimpleNamespace(id=5)
        chunks = [
            {
                "chunk_id": 7,
                "video_id": 8,
                "start_time": 30.0,
                "end_time": 50.0,
                "timestamp_formatted": "00:30 – 00:50",
                "text": "The lecture discusses model evaluation.",
                "relevance_score": 0.8,
            }
        ]
        request = ChatRequest(video_id=8, question="How does an unrelated device work?")

        with (
            patch("app.api.v1.endpoints.chat.get_user_video_or_404", return_value=video),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.interpret_question",
                return_value=QuestionInterpretation(
                    standalone_question=request.question,
                    search_queries=[request.question],
                    chronological=False,
                    question_parts=[request.question],
                ),
            ),
            patch(
                "app.api.v1.endpoints.chat.rag_service.retrieve_question_chunks",
                return_value=chunks,
            ),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.generate_rag_answer",
                return_value={
                    "found_in_lecture": False,
                    "answer": "I couldn't find enough information about that in the video.",
                    "explanation": "No verified video evidence supports the question.",
                },
            ),
            patch(
                "app.api.v1.endpoints.chat._persist_chat_exchange",
                return_value=(
                    SimpleNamespace(id=12),
                    SimpleNamespace(id=34),
                ),
            ),
            self.assertLogs("app.api.endpoints", level="INFO") as logs,
        ):
            response = asyncio.run(
                chat(request=request, db=Mock(), current_user=user)
            )

        self.assertFalse(response.found_in_lecture)
        self.assertEqual(
            response.answer,
            "I couldn't find enough information about that in the video.",
        )
        self.assertEqual(response.sources, [])
        log_output = "\n".join(logs.output)
        self.assertIn("interpreted_question=How does an unrelated device work?", log_output)
        self.assertIn("fallback_used=False", log_output)
        self.assertIn("all_evidence_matches_selected_video=True", log_output)
        self.assertIn("found_in_lecture=False", log_output)
        self.assertIn("fallback_reason=No verified video evidence supports the question.", log_output)
        self.assertNotIn("The lecture discusses model evaluation.", log_output)

    def test_chat_returns_clear_rate_limit_error(self):
        request = ChatRequest(video_id=8, question="What is RAG?")
        with (
            patch(
                "app.api.v1.endpoints.chat.get_user_video_or_404",
                return_value=SimpleNamespace(
                    id=8,
                    title="Machine Learning",
                    transcript_status="ready",
                ),
            ),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.interpret_question",
                side_effect=GroqAPIError(
                    429,
                    "Question interpretation",
                    "Groq rate limit reached. Wait briefly, then try again.",
                ),
            ),
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    chat(
                        request=request,
                        db=Mock(),
                        current_user=SimpleNamespace(id=5),
                    )
                )

        self.assertEqual(error.exception.status_code, 429)
        self.assertIn("rate limit", error.exception.detail)

    def test_chat_maps_groq_model_errors_without_using_upstream_http_status(self):
        request = ChatRequest(video_id=8, question="How does RAG work?")
        with (
            patch(
                "app.api.v1.endpoints.chat.get_user_video_or_404",
                return_value=SimpleNamespace(
                    id=8,
                    title="Machine Learning",
                    transcript_status="ready",
                ),
            ),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.interpret_question",
                side_effect=GroqAPIError(
                    404,
                    "Question interpretation",
                    model="openai/gpt-oss-20b",
                    provider_message="Unknown model",
                    request_id="req_test_123",
                ),
            ),
        ):
            with self.assertLogs("app.api.endpoints", level="ERROR") as logs:
                with self.assertRaises(HTTPException) as error:
                    asyncio.run(
                        chat(
                            request=request,
                            db=Mock(),
                            current_user=SimpleNamespace(id=5),
                        )
                    )

        self.assertEqual(error.exception.status_code, 502)
        self.assertIn("GROQ_MODEL", error.exception.detail)
        log_output = "\n".join(logs.output)
        self.assertIn("stage=question interpretation", log_output)
        self.assertIn("operation=Question interpretation", log_output)
        self.assertIn("selected_model=openai/gpt-oss-20b", log_output)
        self.assertIn("exception_class=GroqAPIError", log_output)
        self.assertIn("provider_status_code=404", log_output)
        self.assertIn("provider_error=Unknown model", log_output)
        self.assertIn("Traceback", log_output)

    def test_unexpected_chat_exception_logs_traceback_without_request_data(self):
        private_question = "PRIVATE_QUESTION_CONTENT_987"
        request = ChatRequest(video_id=8, question=private_question)
        with (
            patch(
                "app.api.v1.endpoints.chat.get_user_video_or_404",
                return_value=SimpleNamespace(
                    id=8,
                    title="Machine Learning",
                    transcript_status="ready",
                ),
            ),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.interpret_question",
                side_effect=RuntimeError(private_question),
            ),
        ):
            with self.assertLogs("app.api.endpoints", level="ERROR") as logs:
                with self.assertRaisesRegex(RuntimeError, private_question):
                    asyncio.run(
                        chat(
                            request=request,
                            db=Mock(),
                            current_user=SimpleNamespace(id=5),
                        )
                    )

        log_output = "\n".join(logs.output)
        self.assertIn("stage=question interpretation", log_output)
        self.assertIn("exception_class=RuntimeError", log_output)
        self.assertIn("Traceback", log_output)
        self.assertNotIn(private_question, log_output)

    def test_recent_conversation_context_is_limited_and_chronological(self):
        messages = [
            Mock(sender="assistant", text="They used gradient descent.", id=4),
            Mock(sender="user", text="How did they solve it?", id=3),
            Mock(sender="assistant", text="The problem was overfitting.", id=2),
            Mock(sender="user", text="What was the main problem?", id=1),
        ]
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = messages

        context = _load_recent_conversation_context(db, conversation_id=12)

        db.query.return_value.filter.return_value.order_by.return_value.limit.assert_called_once_with(4)
        self.assertEqual(
            context,
            [
                {"sender": "user", "text": "What was the main problem?"},
                {"sender": "assistant", "text": "The problem was overfitting."},
                {"sender": "user", "text": "How did they solve it?"},
                {"sender": "assistant", "text": "They used gradient descent."},
            ],
        )

    def test_follow_up_is_rewritten_using_recent_conversation(self):
        service = CloudAIService()
        expected_query = "How did the lecture address the overfitting problem?"
        history = [
            {"sender": "user", "text": "What was the main problem discussed?"},
            {"sender": "assistant", "text": "The lecture discussed overfitting."},
        ]

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                return_value=json.dumps({
                    "standalone_question": expected_query,
                    "question_parts": [expected_query],
                    "search_queries": [expected_query],
                    "chronological": False,
                }),
            ) as generate_response,
        ):
            result = service.contextualize_question(
                "How did they solve it?",
                conversation_history=history,
                video_title="Machine Learning",
            )

        self.assertEqual(result, expected_query)
        prompt = generate_response.call_args.args[0]
        self.assertIn("What was the main problem discussed?", prompt)
        self.assertIn("The lecture discussed overfitting.", prompt)
        self.assertIn("How did they solve it?", prompt)

    def test_five_follow_up_question_forms_use_the_latest_exchange(self):
        service = CloudAIService()
        cases = [
            (
                "How does it work?",
                "How does retrieval-augmented generation work?",
                "The video discusses RAG.",
            ),
            (
                "When?",
                "When did X develop the system?",
                "X developed the system.",
            ),
            (
                "Why?",
                "Why did Method B reduce errors?",
                "Method B performed best because it reduced errors.",
            ),
            (
                "What about the second one?",
                "What does cramming involve in the lecture?",
                "The lecture compares spacing and cramming; spacing distributes review.",
            ),
            (
                "How did they respond?",
                "How did the team respond to the missed delivery and delayed launch?",
                "The team delayed the launch after a supplier missed delivery.",
            ),
        ]
        older_exchange = [
            {"sender": "user", "text": "What is the unrelated topic?"},
            {"sender": "assistant", "text": "The unrelated topic is cloud storage."},
        ]

        for follow_up, expected_query, previous_answer in cases:
            with self.subTest(follow_up=follow_up):
                history = [
                    *older_exchange,
                    {"sender": "user", "text": "What was discussed?"},
                    {"sender": "assistant", "text": previous_answer},
                ]
                model_result = {
                    "standalone_question": expected_query,
                    "question_parts": [expected_query],
                    "search_queries": [expected_query],
                    "chronological": False,
                }
                with patch.object(
                    service,
                    "_generate_json_response",
                    return_value=json.dumps(model_result),
                ) as generate_response, patch.object(
                    service,
                    "is_configured",
                    return_value=True,
                ):
                    result = service.interpret_question(
                        follow_up,
                        conversation_history=history,
                        video_title="Lecture",
                    )

                prompt = generate_response.call_args.args[0]
                self.assertEqual(result.standalone_question, expected_query)
                self.assertIn(previous_answer, prompt)
                self.assertIn(follow_up, prompt)
                self.assertNotIn("cloud storage", prompt)

    def test_simple_factual_question_skips_extra_interpretation_call(self):
        service = CloudAIService()
        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(service, "_generate_json_response") as generate_response,
        ):
            result = service.interpret_question(
                "What is RAG?",
                conversation_history=[
                    {"sender": "user", "text": "What is the main technology?"},
                    {"sender": "assistant", "text": "The video discusses RAG."},
                ],
            )

        self.assertEqual(result.standalone_question, "What is RAG?")
        self.assertEqual(result.question_parts, ["What is RAG?"])
        self.assertEqual(result.search_queries, ["What is RAG?"])
        generate_response.assert_not_called()

    def test_interpreter_falls_back_to_original_question_when_unavailable(self):
        service = CloudAIService()
        service.groq_api_key = ""
        with (
            patch.object(service, "_generate_json_response") as generate_response,
        ):
            result = service.contextualize_question("How did they solve it?")

        self.assertEqual(result, "How did they solve it?")
        generate_response.assert_not_called()

    def test_interpreter_falls_back_to_original_question_for_invalid_response(self):
        service = CloudAIService()
        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(service, "_generate_json_response", return_value="not valid JSON"),
        ):
            result = service.contextualize_question("How did they solve it?")

        self.assertEqual(result, "How did they solve it?")

    def test_interpreter_uses_strict_schema_for_valid_json_response(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        service.groq_fast_model = "fast-test-model"
        expected = {
            "standalone_question": "How did the lecture address the issue?",
            "question_parts": ["How did the lecture address the issue?"],
            "search_queries": ["How did the lecture address the issue?"],
            "chronological": False,
        }
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=json.dumps(expected))
                )
            ]
        )

        with patch("groq.Groq", return_value=client):
            result = service.interpret_question(
                "How did they solve it?",
                conversation_history=[
                    {"sender": "user", "text": "What was the issue?"},
                    {"sender": "assistant", "text": "The lecture discussed a delay."},
                ],
            )

        request = client.chat.completions.create.call_args.kwargs
        response_format = request["response_format"]
        schema = response_format["json_schema"]
        self.assertEqual(result.standalone_question, expected["standalone_question"])
        self.assertEqual(result.question_parts, expected["question_parts"])
        self.assertEqual(request["model"], "fast-test-model")
        self.assertEqual(response_format["type"], "json_schema")
        self.assertTrue(schema["strict"])
        self.assertEqual(
            schema["schema"]["required"],
            [
                "standalone_question",
                "question_parts",
                "search_queries",
                "chronological",
            ],
        )
        self.assertFalse(schema["schema"]["additionalProperties"])

    def test_interpreter_rejects_malformed_json_without_inventing_a_result(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="private generated prose")
                )
            ]
        )

        with (
            patch("groq.Groq", return_value=client),
            self.assertLogs("app.services.ai_service", level="WARNING") as logs,
        ):
            result = service.interpret_question("How did they solve it?")

        self.assertEqual(result.standalone_question, "How did they solve it?")
        self.assertEqual(result.question_parts, ["How did they solve it?"])
        self.assertEqual(result.search_queries, ["How did they solve it?"])
        self.assertEqual(client.chat.completions.create.call_count, 1)
        self.assertNotIn("private generated prose", "\n".join(logs.output))

    def test_interpreter_uses_plain_text_fallback_after_json_mode_400(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        service.groq_fast_model = "fast-test-model"
        expected = {
            "standalone_question": "How did the lecture address the issue?",
            "question_parts": ["How did the lecture address the issue?"],
            "search_queries": ["How did the lecture address the issue?"],
            "chronological": False,
        }
        provider_error = RuntimeError(
            "Failed to generate JSON. Please adjust your prompt."
        )
        provider_error.status_code = 400
        provider_error.body = {
            "error": {
                "message": "Failed to generate JSON. Please adjust your prompt.",
                "failed_generation": "private provider output",
            }
        }
        client = Mock()
        client.chat.completions.create.side_effect = [
            provider_error,
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=json.dumps(expected))
                    )
                ]
            ),
        ]

        with (
            patch("groq.Groq", return_value=client),
            patch("app.services.ai_service.time.sleep") as sleep,
            self.assertLogs("app.services.ai_service", level="WARNING") as logs,
        ):
            result = service.interpret_question(
                "How did they solve it?",
                conversation_history=[
                    {"sender": "user", "text": "What was the issue?"},
                    {"sender": "assistant", "text": "The lecture discussed a delay."},
                ],
            )

        structured_request, fallback_request = (
            client.chat.completions.create.call_args_list
        )
        self.assertEqual(result.standalone_question, expected["standalone_question"])
        self.assertEqual(client.chat.completions.create.call_count, 2)
        self.assertEqual(
            structured_request.kwargs["response_format"]["type"],
            "json_schema",
        )
        self.assertNotIn("response_format", fallback_request.kwargs)
        self.assertIn(
            "Do not include markdown fences",
            fallback_request.kwargs["messages"][0]["content"],
        )
        self.assertEqual(structured_request.kwargs["model"], "fast-test-model")
        self.assertEqual(fallback_request.kwargs["model"], "fast-test-model")
        sleep.assert_not_called()
        self.assertNotIn("private provider output", "\n".join(logs.output))

    def test_interpreter_missing_required_fields_uses_original_question(self):
        service = CloudAIService()
        service.groq_api_key = "test-groq-key"
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps({
                            "question_parts": ["different invented question"],
                            "search_queries": ["different invented question"],
                            "chronological": False,
                        })
                    )
                )
            ]
        )

        with patch("groq.Groq", return_value=client):
            result = service.interpret_question("How did they solve it?")

        self.assertEqual(result.standalone_question, "How did they solve it?")
        self.assertEqual(result.question_parts, ["How did they solve it?"])
        self.assertEqual(result.search_queries, ["How did they solve it?"])
        self.assertEqual(client.chat.completions.create.call_count, 1)

    def test_interpreter_expands_causal_questions_into_multiple_facets(self):
        service = CloudAIService()
        model_result = {
            "standalone_question": "Why did the company change its strategy?",
            "question_parts": [
                "Why did the company change its strategy?"
            ],
            "search_queries": [
                "What was the company's previous strategy?",
                "What problems or business challenges did it face?",
                "What reasons or motivations drove the change?",
                "What new strategy did the company adopt?",
            ],
            "chronological": False,
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                return_value=json.dumps(model_result),
            ) as generate_response,
        ):
            result = service.interpret_question(
                "Why did the company change its strategy?"
            )

        self.assertEqual(result.standalone_question, model_result["standalone_question"])
        self.assertEqual(
            result.search_queries,
            [
                model_result["standalone_question"],
                *model_result["search_queries"],
            ],
        )
        self.assertFalse(result.chronological)
        prompt = generate_response.call_args.args[0]
        self.assertIn("prior approach or state", prompt)
        self.assertIn("problems or pressures", prompt)






    def test_answer_format_adapts_to_question_type_and_complexity(self):
        cases = [
            (
                "What year was the method introduced?",
                ["What year was the method introduced?"],
                "lead with a direct answer",
            ),
            (
                "Why did the team change the method?",
                ["Why did the team change the method?"],
                "state the video-supported reason directly",
            ),
            (
                "How does the process work?",
                ["How does the process work?"],
                "use numbered steps only when the video supports a distinct sequence",
            ),
            (
                "Compare method A and method B.",
                ["Compare method A and method B."],
                "clearly compare them on the same relevant dimensions",
            ),
            (
                "List the main reasons for the change.",
                ["List the main reasons for the change."],
                "use concise Markdown bullet points",
            ),
            (
                "What are three reasons for the change?",
                ["What are three reasons for the change?"],
                "use concise Markdown bullet points",
            ),
            (
                "How many methods did they test?",
                ["How many methods did they test?"],
                "lead with a direct answer",
            ),
            (
                "Summarize the key points.",
                ["Summarize the key points."],
                "synthesize all relevant retrieved sections",
            ),
            (
                "What happened first, next, and finally?",
                ["What happened first, next, and finally?"],
                "preserve the order stated in the video",
            ),
            (
                "What is X, why does it matter, and how is it used?",
                ["What is X?", "Why does it matter?", "How is it used?"],
                "answer every requested part separately, in the order asked",
            ),
        ]

        for question, parts, expected_instruction in cases:
            with self.subTest(question=question):
                instruction = _question_format_instruction(question, parts)
                self.assertIn(expected_instruction, instruction)

        self.assertIn(
            "Keep a simple question's answer short and direct",
            _question_format_instruction(
                "What year was the method introduced?",
                ["What year was the method introduced?"],
            ),
        )
        self.assertIn(
            "Provide enough detail to fully answer the question",
            _question_format_instruction(
                "What is X, why does it matter, and how is it used?",
                ["What is X?", "Why does it matter?", "How is it used?"],
            ),
        )

    def test_answer_prompt_receives_original_question_and_context(self):
        service = CloudAIService()
        quote = "The model uses regularization to reduce overfitting."
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "supported", "missing_information": []}
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "Regularization was used to reduce overfitting.",
                    "source_id": "segment_1",
                    "quote": quote,
                }
            ],
        }
        response = {
            "evidence_status": "supported",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "answer": "The lecture addresses overfitting with regularization.",
                    "supporting_evidence": [quote],
                }
            ],
            "explanation": "The retrieved excerpt states that regularization was used.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": [],
        }
        history = [
            {"sender": "user", "text": "What was the main problem discussed?"},
            {"sender": "assistant", "text": "The lecture discussed overfitting."},
        ]

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(response),
                    json.dumps(audit),
                ],
            ) as generate_response,
        ):
            result = service.generate_rag_answer(
                question="How did they solve it?",
                retrieval_question="How did the lecture address the overfitting problem?",
                conversation_history=history,
                video_title="Machine Learning",
                evidence_chunks=[
                    {
                        "timestamp_formatted": "02:10 – 02:40",
                        "start_time": 130.0,
                        "text": quote,
                    }
                ],
                visual_evidence={
                    "frame_id": 7,
                    "video_id": 3,
                    "timestamp": 131.0,
                    "timestamp_formatted": "02:11",
                    "image_url": "/api/videos/3/frames/7/image",
                    "visual_description": "A code editor is shown.",
                    "ocr_text": "value_1 != 0\nx = 10",
                },
            )

        self.assertEqual(
            result["answer"],
            response["part_answers"][0]["answer"],
        )
        self.assertEqual(generate_response.call_count, 3)
        verification_prompt = generate_response.call_args_list[0].args[0]
        self.assertIn("Do not answer the student", verification_prompt)
        self.assertIn("Evidence type: TRANSCRIPT", verification_prompt)
        self.assertIn("Evidence type: FRAME", verification_prompt)
        self.assertIn(
            "OCR DETECTED TEXT (verbatim Tesseract output; may contain recognition errors):",
            verification_prompt,
        )
        self.assertIn("value_1 != 0\nx = 10", verification_prompt)
        self.assertIn("FRAME DESCRIPTION (AI-generated visual interpretation; not OCR):", verification_prompt)
        self.assertIn("frame_id: 7", verification_prompt)
        self.assertIn("/api/videos/3/frames/7/image", verification_prompt)
        answer_prompt = generate_response.call_args_list[1].args[0]
        self.assertIn("How did they solve it?", answer_prompt)
        self.assertIn("How did the lecture address the overfitting problem?", answer_prompt)
        self.assertIn("Question-specific format", answer_prompt)
        self.assertIn("PROFESSIONAL RESPONSE STANDARD", answer_prompt)
        self.assertIn("Lead with a direct answer", answer_prompt)
        self.assertIn("For how questions, explain the process or mechanism", answer_prompt)
        self.assertIn(quote, answer_prompt)
        self.assertNotIn("The lecture discussed overfitting.", answer_prompt)
        audit_call = generate_response.call_args_list[2]
        self.assertIn("final factual-grounding checker", audit_call.args[0])
        response_format = audit_call.kwargs["response_format"]
        schema = response_format["json_schema"]
        self.assertEqual(response_format["type"], "json_schema")
        self.assertTrue(schema["strict"])
        self.assertEqual(
            schema["schema"]["required"],
            [
                "all_claims_supported",
                "all_question_parts_answered",
                "conflicts_acknowledged",
                "unsupported_claims",
            ],
        )
        self.assertFalse(schema["schema"]["additionalProperties"])
        audit_validator = audit_call.kwargs["response_validator"]
        self.assertTrue(audit_validator(json.dumps(audit)))
        self.assertFalse(audit_validator("not JSON"))

    def test_unsupported_context_is_refused_before_answer_generation(self):
        service = CloudAIService()
        verification = {
            "part_coverage": [
                {
                    "part_index": 1,
                    "status": "unsupported",
                    "missing_information": ["the requested fact"],
                }
            ],
            "supported_points": [],
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                return_value=json.dumps(verification),
            ) as generate_response,
        ):
            result = service.generate_rag_answer(
                question="What was the exact result?",
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "timestamp_formatted": "01:00",
                        "start_time": 60.0,
                        "text": "The lecture introduces the topic.",
                    }
                ],
            )

        self.assertEqual(
            result["answer"],
            "I couldn't find enough information about that in the video.",
        )
        self.assertFalse(result["found_in_lecture"])
        generate_response.assert_called_once()

    def test_verifier_logs_point_validation_rejection_counts_without_content(self):
        service = CloudAIService()
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "partial", "missing_information": []},
                {"part_index": 2, "status": "unsupported", "missing_information": []},
            ],
            "supported_points": [
                {
                    "part_index": 3,
                    "claim": "An invalid part index.",
                    "source_id": "segment_1",
                    "quote": "Evidence sentence.",
                },
                {
                    "part_index": 1,
                    "claim": "A point with an unknown source.",
                    "source_id": "unknown_segment",
                    "quote": "Evidence sentence.",
                },
                {
                    "part_index": 2,
                    "claim": "Another point with an unknown source.",
                    "source_id": "another_unknown_segment",
                    "quote": "Evidence sentence.",
                },
                {
                    "part_index": 1,
                    "claim": "A point with a mismatched quote.",
                    "source_id": "segment_1",
                    "quote": "This quote is absent.",
                },
            ],
        }
        question = "Sensitive question wording should not be logged."
        evidence_text = "Evidence sentence."

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                return_value=json.dumps(verification),
            ),
            self.assertLogs("app.services.ai_service", level="INFO") as logs,
        ):
            result = service.generate_rag_answer(
                question=question,
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "video_id": 75,
                        "timestamp_formatted": "01:00",
                        "start_time": 60.0,
                        "text": evidence_text,
                    }
                ],
                question_parts=["Explain the first point.", "Explain the second point."],
            )

        log_output = "\n".join(logs.output)
        self.assertFalse(result["found_in_lecture"])
        self.assertIn("requested_parts=2", log_output)
        self.assertIn(
            "coverage_statuses=['1:partial', '2:unsupported']",
            log_output,
        )
        self.assertIn("coverage_part_counts_unsupported=1", log_output)
        self.assertIn("coverage_part_counts_partial=1", log_output)
        self.assertIn("points_by_coverage_status_unsupported=1", log_output)
        self.assertIn("points_by_coverage_status_partial=2", log_output)
        self.assertIn("total_evidence_points=4", log_output)
        self.assertIn("discarded_invalid_question_part_index=1", log_output)
        self.assertIn("discarded_unknown_source_id=2", log_output)
        self.assertIn("discarded_quote_mismatch=1", log_output)
        self.assertIn("final_accepted_supported_points=0", log_output)
        self.assertIn(
            "rejection_reason=all_points_rejected:invalid_question_part_index+"
            "unknown_source_id+quote_mismatch",
            log_output,
        )
        self.assertNotIn(question, log_output)
        self.assertNotIn(evidence_text, log_output)

    def test_answer_with_unverified_quote_is_rejected(self):
        service = CloudAIService()
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "supported", "missing_information": []}
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "The lecture describes regularization.",
                    "source_id": "segment_1",
                    "quote": "Regularization reduces overfitting.",
                }
            ],
        }
        unverified_answer = {
            "evidence_status": "supported",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "answer": "It reduced error by 90%.",
                    "supporting_evidence": ["The error decreased by 90%."],
                }
            ],
            "explanation": "The video explains the result.",
            "visual_explanation": None,
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[json.dumps(verification), json.dumps(unverified_answer)],
            ),
        ):
            result = service.generate_rag_answer(
                question="What was the result?",
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "timestamp_formatted": "01:00",
                        "start_time": 60.0,
                        "text": "Regularization reduces overfitting.",
                    }
                ],
            )

        self.assertFalse(result["found_in_lecture"])
        self.assertEqual(
            result["answer"],
            "I couldn't find enough information about that in the video.",
        )

    def test_answer_with_unsupported_number_is_rejected_by_final_audit(self):
        service = CloudAIService()
        quote = "The strategy reduced customer churn."
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "supported", "missing_information": []}
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "The strategy reduced customer churn.",
                    "source_id": "segment_1",
                    "quote": quote,
                }
            ],
        }
        response = {
            "evidence_status": "supported",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "answer": "The strategy reduced customer churn by 90%.",
                    "supporting_evidence": [quote],
                }
            ],
            "explanation": "The lecture states the strategy reduced churn.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": False,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": ["90%"],
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(response),
                    json.dumps(audit),
                ],
            ),
        ):
            result = service.generate_rag_answer(
                question="How much did churn decrease?",
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "timestamp_formatted": "02:00",
                        "start_time": 120.0,
                        "text": quote,
                    }
                ],
            )

        self.assertFalse(result["found_in_lecture"])
        self.assertEqual(
            result["answer"],
            "I couldn't find enough information about that in the video.",
        )

    def test_partial_evidence_is_explicitly_labeled(self):
        service = CloudAIService()
        quote = "The strategy reduced customer churn."
        verification = {
            "part_coverage": [
                {
                    "part_index": 1,
                    "status": "partial",
                    "missing_information": ["the exact percentage reduction"],
                }
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "The strategy reduced customer churn.",
                    "source_id": "segment_1",
                    "quote": quote,
                }
            ],
        }
        response = {
            "evidence_status": "partial",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "partial",
                    "answer": "The video confirms that churn decreased.",
                    "supporting_evidence": [quote],
                }
            ],
            "explanation": "The transcript states that the strategy reduced churn.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": [],
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(response),
                    json.dumps(audit),
                ],
            ),
        ):
            result = service.generate_rag_answer(
                question="By what percentage did churn decrease?",
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "timestamp_formatted": "02:00",
                        "start_time": 120.0,
                        "text": quote,
                    }
                ],
            )

        self.assertTrue(result["found_in_lecture"])
        self.assertIn("does not provide enough information", result["answer"])
        self.assertIn("the exact percentage reduction", result["answer"])

    def test_conflicting_video_evidence_is_reported_with_both_quotes(self):
        service = CloudAIService()
        first_quote = "The company launched the product in 2018."
        second_quote = "The product launch took place in 2020."
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "conflicting", "missing_information": []}
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "The product launched in 2018.",
                    "source_id": "segment_1",
                    "quote": first_quote,
                },
                {
                    "part_index": 1,
                    "claim": "The product launched in 2020.",
                    "source_id": "segment_2",
                    "quote": second_quote,
                },
            ],
        }
        response = {
            "evidence_status": "conflicting",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "conflicting",
                    "answer": "The video gives two different launch years.",
                    "supporting_evidence": [first_quote, second_quote],
                }
            ],
            "explanation": "Both statements are present in retrieved sections.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": True,
            "unsupported_claims": [],
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(response),
                    json.dumps(audit),
                ],
            ),
        ):
            result = service.generate_rag_answer(
                question="When did the company launch the product?",
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "timestamp_formatted": "01:00",
                        "start_time": 60.0,
                        "text": first_quote,
                    },
                    {
                        "timestamp_formatted": "05:00",
                        "start_time": 300.0,
                        "text": second_quote,
                    },
                ],
            )

        self.assertTrue(result["found_in_lecture"])
        self.assertIn("conflicting statements", result["answer"])
        self.assertIn(first_quote, result["answer"])
        self.assertIn(second_quote, result["answer"])

    def test_chat_uses_contextualized_query_and_recent_conversation(self):
        video = SimpleNamespace(id=8, title="Machine Learning")
        user = SimpleNamespace(id=5)
        conversation = SimpleNamespace(id=12, user_id=5, video_id=8)
        messages = [
            SimpleNamespace(sender="assistant", text="The lecture discussed overfitting.", id=2),
            SimpleNamespace(sender="user", text="What was the main problem discussed?", id=1),
        ]
        conversation_query = Mock()
        conversation_query.filter.return_value.first.return_value = conversation
        message_query = Mock()
        message_query.filter.return_value.order_by.return_value.limit.return_value.all.return_value = messages
        db = Mock()
        db.query.side_effect = lambda model: {
            Conversation: conversation_query,
            Message: message_query,
        }[model]
        request = ChatRequest(
            video_id=8,
            question="How did they solve it according to the slide?",
            conversation_id=12,
            show_visual_evidence=True,
        )
        chunks = [
            {
                "chunk_id": 3,
                "video_id": 8,
                "start_time": 130.0,
                "end_time": 160.0,
                "timestamp_formatted": "02:10 – 02:40",
                "text": "The model uses regularization to reduce overfitting.",
                "relevance_score": 0.9,
            },
            {
                "chunk_id": 7,
                "video_id": 8,
                "start_time": 260.0,
                "end_time": 290.0,
                "timestamp_formatted": "04:20 – 04:50",
                "text": "The regularization method improved validation performance.",
                "relevance_score": 0.8,
            },
        ]
        visual_evidence = {
            "frame_id": 9,
            "frame_index": 2,
            "timestamp": 130.0,
            "timestamp_formatted": "02:10",
            "image_url": "/api/videos/8/frames/9/image",
            "visual_description": "A slide shows a regularization formula.",
            "ocr_text": "Regularization",
            "relevance_score": 0.8,
        }

        with (
            patch("app.api.v1.endpoints.chat.get_user_video_or_404", return_value=video),
            patch("app.api.v1.endpoints.chat.rag_service.retrieve_question_chunks", return_value=chunks) as retrieve,
            patch(
                "app.api.v1.endpoints.chat.rag_service.retrieve_relevant_frames",
                return_value=[visual_evidence],
            ) as retrieve_frames,
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.interpret_question",
                return_value=QuestionInterpretation(
                    standalone_question="How did the lecture address the overfitting problem?",
                    search_queries=[
                        "How did the lecture address the overfitting problem?",
                        "What solution was used for overfitting?",
                    ],
                    chronological=False,
                    question_parts=["How did the lecture address the overfitting problem?"],
                ),
            ),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.generate_rag_answer",
                return_value={
                    "found_in_lecture": True,
                    "answer": "It used regularization.",
                    "explanation": "Regularization reduced model complexity.",
                    "primary_timestamp": "04:20 – 04:50",
                    "primary_evidence": "The regularization method improved validation performance.",
                    "primary_start_time": 260.0,
                    "primary_end_time": 290.0,
                    "evidence_sources": [
                        {
                            "source_id": "transcript:8:7",
                            "chunk_id": 7,
                            "video_id": 8,
                            "start_time": 260.0,
                            "end_time": 290.0,
                            "timestamp": "04:20 – 04:50",
                            "text": "The regularization method improved validation performance.",
                            "relevance_score": 0.8,
                        },
                        {
                            "source_id": "transcript:8:3",
                            "chunk_id": 3,
                            "video_id": 8,
                            "start_time": 130.0,
                            "end_time": 160.0,
                            "timestamp": "02:10 – 02:40",
                            "text": "The model uses regularization to reduce overfitting.",
                            "relevance_score": 0.9,
                        },
                    ],
                    "visual_explanation": "A slide shows a regularization formula.",
                },
            ) as generate_answer,
        ):
            response = asyncio.run(chat(request=request, db=db, current_user=user))

        self.assertEqual(
            retrieve.call_args.kwargs["retrieval_question"],
            "How did the lecture address the overfitting problem?",
        )
        self.assertEqual(
            retrieve.call_args.kwargs["question"],
            "How did they solve it according to the slide?",
        )
        self.assertEqual(
            retrieve.call_args.kwargs["search_queries"],
            [
                "How did the lecture address the overfitting problem?",
                "What solution was used for overfitting?",
            ],
        )
        self.assertFalse(retrieve.call_args.kwargs["preserve_chronology"])
        self.assertEqual(
            retrieve_frames.call_args.kwargs["query"],
            "How did the lecture address the overfitting problem?",
        )
        answer_kwargs = generate_answer.call_args.kwargs
        self.assertEqual(
            answer_kwargs["question"],
            "How did they solve it according to the slide?",
        )
        self.assertEqual(
            answer_kwargs["retrieval_question"],
            "How did the lecture address the overfitting problem?",
        )
        self.assertEqual(
            answer_kwargs["question_parts"],
            ["How did the lecture address the overfitting problem?"],
        )
        self.assertEqual(
            answer_kwargs["conversation_history"],
            [
                {"sender": "user", "text": "What was the main problem discussed?"},
                {"sender": "assistant", "text": "The lecture discussed overfitting."},
            ],
        )
        self.assertEqual(answer_kwargs["visual_evidence"], visual_evidence)
        self.assertEqual(response.answer, "It used regularization.")
        self.assertEqual(response.timestamp, "04:20 – 04:50")
        self.assertEqual(response.start_time, 260.0)
        self.assertEqual(response.end_time, 290.0)
        self.assertEqual(len(response.sources), 2)
        self.assertEqual(
            [source.source_id for source in response.sources],
            ["transcript:8:7", "transcript:8:3"],
        )
        self.assertEqual(response.sources[0].chunk_id, 7)
        self.assertEqual(response.sources[0].video_id, 8)
        self.assertEqual(response.sources[0].start_time, 260.0)
        self.assertEqual(response.sources[1].chunk_id, 3)
        self.assertEqual(response.sources[1].start_time, 130.0)

    def test_chat_does_not_reuse_a_conversation_from_another_video(self):
        video = SimpleNamespace(
            id=8,
            title="Selected video",
            transcript_status="ready",
        )
        user = SimpleNamespace(id=5)
        conversation = SimpleNamespace(id=12, user_id=5, video_id=9)
        conversation_query = Mock()
        conversation_query.filter.return_value.first.return_value = conversation
        db = Mock()
        db.query.return_value = conversation_query
        request = ChatRequest(
            video_id=8,
            question="What does this lecture explain?",
            conversation_id=12,
            show_visual_evidence=False,
        )

        with (
            patch("app.api.v1.endpoints.chat.get_user_video_or_404", return_value=video),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.interpret_question",
                return_value=QuestionInterpretation(
                    standalone_question=request.question,
                    search_queries=[request.question],
                    chronological=False,
                    question_parts=[request.question],
                ),
            ) as interpret,
            patch(
                "app.api.v1.endpoints.chat.rag_service.retrieve_question_chunks",
                return_value=[],
            ),
            patch(
                "app.api.v1.endpoints.chat.cloud_ai_service.generate_rag_answer",
                return_value={
                    "found_in_lecture": False,
                    "answer": "No supporting evidence was found.",
                    "explanation": "No retrieved evidence.",
                },
            ) as generate_answer,
            patch(
                "app.api.v1.endpoints.chat._persist_chat_exchange",
                return_value=(
                    SimpleNamespace(id=34),
                    SimpleNamespace(id=35),
                ),
            ) as persist_exchange,
            self.assertLogs("app.api.endpoints", level="WARNING") as logs,
        ):
            asyncio.run(chat(request=request, db=db, current_user=user))

        self.assertIn("conversation video mismatch", "\n".join(logs.output))
        self.assertIsNone(persist_exchange.call_args.kwargs["conversation"])
        self.assertEqual(persist_exchange.call_args.kwargs["video_id"], 8)
        self.assertEqual(generate_answer.call_args.kwargs["video_id"], 8)
        self.assertEqual(interpret.call_args.kwargs["conversation_history"], [])


class MultiPartAnswerTests(unittest.TestCase):
    def test_five_complex_questions_answer_every_part_from_its_own_evidence(self):
        cases = [
            (
                "What problem did they identify, what solution did they propose, and what result followed?",
                [
                    ("What problem did they identify?", "Attendance dropped because sessions were difficult to access."),
                    ("What solution did they propose?", "We proposed moving classes to a mobile platform."),
                    ("What result followed?", "After launch, attendance increased."),
                ],
            ),
            (
                "What is spaced practice, why does it matter, and how is it used?",
                [
                    ("What is spaced practice?", "Spaced practice means reviewing material across separate sessions."),
                    ("Why does it matter?", "Students retain more when review is distributed."),
                    ("How is it used?", "The instructor asks students to revisit each topic on later days."),
                ],
            ),
            (
                "How do approach A and approach B differ in purpose and outcome?",
                [
                    ("What is approach A's purpose and outcome?", "Approach A prioritizes speed and finishes the task quickly."),
                    ("What is approach B's purpose and outcome?", "Approach B prioritizes accuracy and produces fewer errors."),
                ],
            ),
            (
                "What caused the delay, how did the team respond, and what happened afterward?",
                [
                    ("What caused the delay?", "The supplier delivered the components two weeks late."),
                    ("How did the team respond?", "The team reassigned staff to prepare the remaining work."),
                    ("What happened afterward?", "The revised schedule allowed the project to continue."),
                ],
            ),
            (
                "What steps did they follow from planning through launch?",
                [
                    ("What was the first step?", "First, the team surveyed students about their needs."),
                    ("What did they do next?", "Next, they built a small prototype and tested it."),
                    ("What was the final step?", "Finally, they launched the revised course to all students."),
                ],
            ),
        ]

        for question, parts_and_quotes in cases:
            with self.subTest(question=question):
                service = CloudAIService()
                parts = [part for part, _ in parts_and_quotes]
                quotes = [quote for _, quote in parts_and_quotes]
                verification = {
                    "part_coverage": [
                        {
                            "part_index": index,
                            "status": "supported",
                            "missing_information": [],
                        }
                        for index in range(1, len(parts) + 1)
                    ],
                    "supported_points": [
                        {
                            "part_index": index,
                            "claim": quote,
                            "source_id": f"segment_{index}",
                            "quote": quote,
                        }
                        for index, quote in enumerate(quotes, start=1)
                    ],
                }
                interpretation_response = {
                    "standalone_question": question,
                    "question_parts": parts,
                    "search_queries": parts,
                    "chronological": False,
                }
                part_answers = [
                    {
                        "part_index": index,
                        "status": "supported",
                        "answer": f"Part {index}: {quote}",
                        "supporting_evidence": [quote],
                    }
                    for index, quote in enumerate(quotes, start=1)
                ]
                generated_answer = {
                    "evidence_status": "supported",
                    "part_answers": part_answers,
                    "explanation": "Each part is supported by its corresponding video excerpt.",
                    "visual_explanation": None,
                }
                audit = {
                    "all_claims_supported": True,
                    "all_question_parts_answered": True,
                    "conflicts_acknowledged": False,
                    "unsupported_claims": [],
                }
                evidence_chunks = [
                    {
                        "chunk_id": index,
                        "video_id": 8,
                        "end_time": (index * 60.0) + 30.0,
                        "timestamp_formatted": f"0{index}:00",
                        "start_time": index * 60.0,
                        "text": quote,
                    }
                    for index, quote in enumerate(quotes, start=1)
                ]

                with (
                    patch.object(service, "is_configured", return_value=True),
                    patch.object(
                        service,
                        "_generate_json_response",
                        side_effect=[
                            json.dumps(interpretation_response),
                            json.dumps(verification),
                            json.dumps(generated_answer),
                            json.dumps(audit),
                        ],
                    ) as generate_response,
                ):
                    interpretation = service.interpret_question(question)
                    result = service.generate_rag_answer(
                        question=question,
                        retrieval_question=interpretation.standalone_question,
                        question_parts=interpretation.question_parts,
                        video_title="Lecture",
                        evidence_chunks=evidence_chunks,
                    )

                self.assertEqual(interpretation.question_parts, parts)
                self.assertTrue(result["found_in_lecture"])
                self.assertEqual(result["primary_timestamp"], "01:00")
                self.assertEqual(result["primary_evidence"], quotes[0])
                self.assertEqual(len(result["evidence_sources"]), len(parts))
                self.assertEqual(
                    [source["start_time"] for source in result["evidence_sources"]],
                    [index * 60.0 for index in range(1, len(parts) + 1)],
                )
                self.assertEqual(
                    [source["text"] for source in result["evidence_sources"]],
                    quotes,
                )
                self.assertTrue(
                    all(source["video_id"] == 8 for source in result["evidence_sources"])
                )
                self.assertEqual(result["answer"].count("\n"), len(parts) - 1)
                for index, (part, quote) in enumerate(parts_and_quotes, start=1):
                    self.assertIn(f"{index}. {part}: Part {index}: {quote}", result["answer"])
                self.assertEqual(generate_response.call_count, 4)
                self.assertIn(
                    "REQUIRED ANSWER PARTS, IN ORDER",
                    generate_response.call_args_list[2].args[0],
                )

    def test_cross_part_citation_uses_only_evidence_verified_for_that_part(self):
        service = CloudAIService()
        quote_one = "Supervised learning uses labeled examples to train a model."
        quote_two = "Classification predicts categories while regression predicts values."
        source_one = _stable_evidence_source_id(
            "TRANSCRIPT", 8, 21, 60.0, 90.0, quote_one
        )
        source_two = _stable_evidence_source_id(
            "TRANSCRIPT", 8, 22, 90.0, 120.0, quote_two
        )
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "supported", "missing_information": []},
                {"part_index": 2, "status": "supported", "missing_information": []},
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "Supervised learning uses labeled examples.",
                    "source_id": source_one,
                    "quote": quote_one,
                },
                {
                    "part_index": 2,
                    "claim": "Classification predicts categories.",
                    "source_id": source_two,
                    "quote": quote_two,
                },
            ],
        }
        answer = {
            "evidence_status": "supported",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "answer": "Supervised learning uses labeled examples.",
                    "supporting_evidence": [source_two],
                },
                {
                    "part_index": 2,
                    "status": "supported",
                    "answer": "Classification predicts categories.",
                    "supporting_evidence": [source_two],
                },
            ],
            "explanation": "Both statements are grounded in the lecture.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": [],
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(answer),
                    json.dumps(audit),
                ],
            ),
        ):
            result = service.generate_rag_answer(
                question="Explain supervised learning and classification.",
                question_parts=[
                    "Explain supervised learning.",
                    "Explain classification.",
                ],
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "chunk_id": 21,
                        "video_id": 8,
                        "start_time": 60.0,
                        "end_time": 90.0,
                        "timestamp_formatted": "01:00",
                        "text": quote_one,
                    },
                    {
                        "chunk_id": 22,
                        "video_id": 8,
                        "start_time": 90.0,
                        "end_time": 120.0,
                        "timestamp_formatted": "01:30",
                        "text": quote_two,
                    },
                ],
            )

        self.assertTrue(result["found_in_lecture"])
        self.assertIn(quote_one, result["primary_evidence"])
        self.assertEqual(
            [source["chunk_id"] for source in result["evidence_sources"]],
            [21, 22],
        )
        self.assertEqual(
            [source["source_id"] for source in result["evidence_sources"]],
            [source_one, source_two],
        )

    def test_one_stable_source_can_be_verified_for_multiple_parts(self):
        service = CloudAIService()
        quote = "A supervised model learns from labeled examples."
        source_id = _stable_evidence_source_id(
            "TRANSCRIPT", 8, 31, 10.0, 20.0, quote
        )
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "supported", "missing_information": []},
                {"part_index": 2, "status": "supported", "missing_information": []},
            ],
            "supported_points": [
                {
                    "part_index": index,
                    "claim": claim,
                    "source_id": source_id,
                    "quote": quote,
                }
                for index, claim in enumerate(
                    [
                        "A supervised model learns from labeled examples.",
                        "Labeled examples are used during training.",
                    ],
                    start=1,
                )
            ],
        }
        answer = {
            "evidence_status": "supported",
            "part_answers": [
                {
                    "part_index": index,
                    "status": "supported",
                    "answer": text,
                    "supporting_evidence": [source_id],
                }
                for index, text in enumerate(
                    [
                        "A supervised model learns from labeled examples.",
                        "Labeled examples are used during training.",
                    ],
                    start=1,
                )
            ],
            "explanation": "The same excerpt supports both parts.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": [],
        }
        evidence_chunk = {
            "chunk_id": 31,
            "video_id": 8,
            "start_time": 10.0,
            "end_time": 20.0,
            "timestamp_formatted": "00:10",
            "text": quote,
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(answer),
                    json.dumps(audit),
                ],
            ),
        ):
            result = service.generate_rag_answer(
                question="Explain supervised learning and its training data.",
                question_parts=[
                    "Explain supervised learning.",
                    "Describe its training data.",
                ],
                video_title="Lecture",
                evidence_chunks=[evidence_chunk],
            )

        self.assertTrue(result["found_in_lecture"])
        self.assertEqual(len(result["evidence_sources"]), 1)

    def test_missing_citation_metadata_uses_part_verified_evidence(self):
        service = CloudAIService()
        quote = "The instructor defines spaced practice as reviewing across sessions."
        source_id = _stable_evidence_source_id(
            "TRANSCRIPT", 8, 51, 15.0, 30.0, quote
        )
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "supported", "missing_information": []}
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "Spaced practice involves reviewing across sessions.",
                    "source_id": source_id,
                    "quote": quote,
                }
            ],
        }
        answer = {
            "evidence_status": "supported",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "answer": "Spaced practice involves reviewing across sessions.",
                }
            ],
            "explanation": "The answer is based on the verified excerpt.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": [],
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(answer),
                    json.dumps(audit),
                ],
            ),
        ):
            result = service.generate_rag_answer(
                question="What is spaced practice?",
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "chunk_id": 51,
                        "video_id": 8,
                        "start_time": 15.0,
                        "end_time": 30.0,
                        "timestamp_formatted": "00:15",
                        "text": quote,
                    }
                ],
            )

        self.assertTrue(result["found_in_lecture"])
        self.assertEqual(result["evidence_sources"][0]["source_id"], source_id)

    def test_stable_transcript_source_id_is_independent_of_retrieval_order(self):
        first = {
            "video_id": 8,
            "chunk_id": 41,
            "start_time": 30.0,
            "end_time": 45.0,
            "text": "The instructor introduces the concept.",
        }
        second = {
            "video_id": 8,
            "chunk_id": 42,
            "start_time": 45.0,
            "end_time": 60.0,
            "text": "The lecture gives an example.",
        }

        def source_id(chunk):
            return _stable_evidence_source_id(
                "TRANSCRIPT",
                chunk["video_id"],
                chunk["chunk_id"],
                chunk["start_time"],
                chunk["end_time"],
                chunk["text"],
            )

        original_order = {source_id(chunk) for chunk in [first, second]}
        reordered_with_duplicate = {
            source_id(chunk) for chunk in [second, first, second]
        }

        self.assertEqual(original_order, reordered_with_duplicate)
        self.assertEqual(len(reordered_with_duplicate), 2)

    def test_unsupported_part_is_called_out_without_losing_supported_parts(self):
        service = CloudAIService()
        quote = "The team introduced weekly review sessions."
        verification = {
            "part_coverage": [
                {"part_index": 1, "status": "supported", "missing_information": []},
                {
                    "part_index": 2,
                    "status": "unsupported",
                    "missing_information": ["the measured outcome"],
                },
            ],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": "The team introduced weekly review sessions.",
                    "source_id": "segment_1",
                    "quote": quote,
                }
            ],
        }
        generated_answer = {
            "evidence_status": "partial",
            "part_answers": [
                {
                    "part_index": 1,
                    "status": "supported",
                    "answer": "The team introduced weekly review sessions.",
                    "supporting_evidence": [quote],
                }
            ],
            "explanation": "The video confirms the action but not its measured outcome.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": [],
        }

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(generated_answer),
                    json.dumps(audit),
                ],
            ),
        ):
            result = service.generate_rag_answer(
                question="What action did they take and what was its measured outcome?",
                question_parts=[
                    "What action did they take?",
                    "What was its measured outcome?",
                ],
                video_title="Lecture",
                evidence_chunks=[
                    {
                        "timestamp_formatted": "02:00",
                        "start_time": 120.0,
                        "text": quote,
                    }
                ],
            )

        self.assertTrue(result["found_in_lecture"])
        self.assertIn("The team introduced weekly review sessions.", result["answer"])
        self.assertIn(
            "The video does not provide enough information about: the measured outcome.",
            result["answer"],
        )


class SummaryAnswerTests(unittest.TestCase):
    def test_video_wide_summary_uses_spread_chronological_chunks(self):
        chunks = [
            SimpleNamespace(
                id=index + 1,
                video_id=8,
                chunk_index=index + 1,
                start_time=float(index * 30),
                end_time=float(index * 30 + 20),
                timestamp_formatted=f"{index:02d}:00 – {index:02d}:20",
                text=f"Lecture topic {index}.",
            )
            for index in range(20)
        ]
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = chunks

        selected = RAGService.retrieve_question_chunks(
            video_id=8,
            question="Give summary of this video",
            retrieval_question="What are the main topics in this video?",
            top_k=5,
            db=db,
            search_queries=["What are the main topics in this video?"],
        )

        self.assertEqual(
            [chunk["chunk_id"] for chunk in selected],
            [1, 6, 11, 15, 20],
        )
        self.assertEqual(
            [chunk["start_time"] for chunk in selected],
            sorted(chunk["start_time"] for chunk in selected),
        )

    def test_topic_specific_summary_keeps_semantic_retrieval(self):
        db = Mock()
        expected = [{"chunk_id": 1, "text": "Recursion evidence."}]

        with (
            patch.object(RAGService, "retrieve_summary_chunks") as summary_retrieval,
            patch.object(RAGService, "retrieve_relevant_chunks", return_value=expected) as retrieval,
        ):
            result = RAGService.retrieve_question_chunks(
                video_id=8,
                question="Summarize recursion",
                retrieval_question="Summarize recursion in the lecture",
                top_k=5,
                db=db,
                search_queries=["What does recursion do?"],
            )

        self.assertEqual(result, expected)
        summary_retrieval.assert_not_called()
        retrieval.assert_called_once()

    def test_important_points_request_uses_video_wide_summary_retrieval(self):
        db = Mock()
        expected = [{"chunk_id": 1, "text": "Important lecture point."}]

        with (
            patch.object(RAGService, "retrieve_summary_chunks", return_value=expected) as summary_retrieval,
            patch.object(RAGService, "retrieve_relevant_chunks") as semantic_retrieval,
        ):
            result = RAGService.retrieve_question_chunks(
                video_id=8,
                question="Give me important points.",
                retrieval_question="What are the key points from the entire video?",
                top_k=5,
                db=db,
                search_queries=["What are the key points from the entire video?"],
            )

        self.assertEqual(result, expected)
        summary_retrieval.assert_called_once_with(8, db)
        semantic_retrieval.assert_not_called()

    def test_summary_verifier_accepts_a_grounded_overview_across_sections(self):
        service = CloudAIService()
        quotes = [
            "A linked list is made of nodes.",
            "Each node stores a pointer to the next node.",
        ]
        verification = {
            "part_coverage": [{"part_index": 1, "status": "supported", "missing_information": []}],
            "supported_points": [
                {
                    "part_index": 1,
                    "claim": quote,
                    "source_id": f"segment_{index}",
                    "quote": quote,
                }
                for index, quote in enumerate(quotes, start=1)
            ],
        }
        generated_answer = {
            "evidence_status": "supported",
            "part_answers": [{
                "part_index": 1,
                "status": "supported",
                "answer": "The lecture explains linked lists as nodes connected by pointers.",
                "supporting_evidence": quotes,
            }],
            "explanation": "This overview combines evidence from two lecture sections.",
            "visual_explanation": None,
        }
        audit = {
            "all_claims_supported": True,
            "all_question_parts_answered": True,
            "conflicts_acknowledged": False,
            "unsupported_claims": [],
        }
        evidence_chunks = [
            {
                "chunk_id": index,
                "video_id": 8,
                "start_time": (index - 1) * 30.0,
                "end_time": (index - 1) * 30.0 + 20.0,
                "timestamp_formatted": (
                    f"00:{(index - 1) * 30:02d} – 00:{(index - 1) * 30 + 20:02d}"
                ),
                "text": quote,
            }
            for index, quote in enumerate(quotes, start=1)
        ]

        with (
            patch.object(service, "is_configured", return_value=True),
            patch.object(
                service,
                "_generate_json_response",
                side_effect=[
                    json.dumps(verification),
                    json.dumps(generated_answer),
                    json.dumps(audit),
                ],
            ) as generate_response,
        ):
            result = service.generate_rag_answer(
                question="Give summary of this video",
                video_title="Linked List Lecture",
                evidence_chunks=evidence_chunks,
                question_parts=["Give summary of this video"],
            )

        self.assertTrue(result["found_in_lecture"])
        self.assertEqual(len(result["evidence_sources"]), 2)
        self.assertIn("summary part supported", generate_response.call_args_list[0].args[0])
        self.assertEqual(
            generate_response.call_args_list[0].kwargs["response_format"]["json_schema"]["name"],
            "rag_evidence_verification",
        )
        self.assertEqual(
            generate_response.call_args_list[1].kwargs["response_format"]["json_schema"]["name"],
            "rag_answer",
        )
        self.assertTrue(
            generate_response.call_args_list[0].kwargs["response_validator"](
                json.dumps(verification)
            )
        )
        self.assertTrue(
            generate_response.call_args_list[1].kwargs["response_validator"](
                json.dumps(generated_answer)
            )
        )


class SemanticRetrievalTests(unittest.TestCase):
    def test_service_orchestrator_uses_interpreted_search_facets(self):
        video = SimpleNamespace(id=8, title="Machine Learning")
        video_query = Mock()
        video_query.filter.return_value.first.return_value = video
        conversation_query = Mock()
        conversation_query.filter.return_value.first.return_value = None
        db = Mock()
        db.query.side_effect = lambda model: {
            Video: video_query,
            Conversation: conversation_query,
        }[model]
        interpretation = QuestionInterpretation(
            standalone_question="Why did the company alter its business approach?",
            search_queries=[
                "Why did the company alter its business approach?",
                "What difficulties did the prior approach create?",
                "What goals motivated the new approach?",
            ],
            chronological=True,
            question_parts=[
                "What difficulties did the prior approach create?",
                "What goals motivated the new approach?",
            ],
        )
        chunks = [
            {
                "chunk_id": 3,
                "video_id": 8,
                "chunk_index": 1,
                "start_time": 30.0,
                "end_time": 50.0,
                "timestamp_formatted": "00:30 – 00:50",
                "text": "The company changed its strategy after market challenges.",
                "relevance_score": 0.8,
            }
        ]

        with (
            patch("app.services.rag_service.cloud_ai_service.interpret_question", return_value=interpretation),
            patch("app.services.rag_service.RAGService.retrieve_relevant_chunks", return_value=chunks) as retrieve,
            patch("app.services.rag_service.RAGService.retrieve_relevant_frames", return_value=[]),
            patch(
                "app.services.rag_service.cloud_ai_service.generate_rag_answer",
                return_value={
                    "found_in_lecture": True,
                    "answer": "It responded to market challenges.",
                    "explanation": "The lecture connected the change to those challenges.",
                    "primary_evidence": chunks[0]["text"],
                    "primary_start_time": chunks[0]["start_time"],
                    "primary_end_time": chunks[0]["end_time"],
                    "evidence_sources": [
                        {
                            "chunk_id": chunks[0]["chunk_id"],
                            "video_id": chunks[0]["video_id"],
                            "start_time": chunks[0]["start_time"],
                            "end_time": chunks[0]["end_time"],
                            "timestamp": chunks[0]["timestamp_formatted"],
                            "text": "The company changed its strategy after market challenges.",
                        }
                    ],
                    "primary_timestamp": "00:30",
                    "visual_explanation": None,
                },
            ) as generate_answer,
        ):
            result = RAGService.answer_question(video_id=8, question="Why change the strategy?", db=db)

        self.assertEqual(retrieve.call_args.kwargs["search_queries"], interpretation.search_queries)
        self.assertTrue(retrieve.call_args.kwargs["preserve_chronology"])
        self.assertEqual(
            generate_answer.call_args.kwargs["question_parts"],
            interpretation.question_parts,
        )
        self.assertEqual(result["answer"], "It responded to market challenges.")
        self.assertEqual(result["timestamp"], "00:30")
        self.assertEqual(result["start_time"], 30.0)
        self.assertEqual(len(result["sources"]), 1)
        self.assertEqual(result["sources"][0]["chunk_id"], chunks[0]["chunk_id"])
        self.assertEqual(
            result["sources"][0]["text"],
            "The company changed its strategy after market challenges.",
        )

    def test_multi_facet_retrieval_covers_sections_and_preserves_chronology(self):
        query = "Why did the company change its strategy?"
        queries = [
            "What problems did the previous strategy cause?",
            "What motivated the new strategy?",
        ]
        chunks = [
            SimpleNamespace(
                id=1,
                video_id=8,
                chunk_index=1,
                start_time=0.0,
                end_time=20.0,
                timestamp_formatted="00:00 – 00:20",
                text="The former strategy struggled to address the market.",
                embedding=_stored_embedding(
                    [0.9, 0.0, 0.0],
                    "The former strategy struggled to address the market.",
                ),
            ),
            SimpleNamespace(
                id=2,
                video_id=8,
                chunk_index=2,
                start_time=60.0,
                end_time=80.0,
                timestamp_formatted="01:00 – 01:20",
                text="The old approach faced growing customer challenges.",
                embedding=_stored_embedding(
                    [0.0, 0.9, 0.0],
                    "The old approach faced growing customer challenges.",
                ),
            ),
            SimpleNamespace(
                id=3,
                video_id=8,
                chunk_index=3,
                start_time=120.0,
                end_time=140.0,
                timestamp_formatted="02:00 – 02:20",
                text="The company adopted a new strategy to meet demand.",
                embedding=_stored_embedding(
                    [0.0, 0.0, 0.9],
                    "The company adopted a new strategy to meet demand.",
                ),
            ),
            SimpleNamespace(
                id=4,
                video_id=8,
                chunk_index=4,
                start_time=180.0,
                end_time=200.0,
                timestamp_formatted="03:00 – 03:20",
                text="Unrelated closing remarks.",
                embedding=_stored_embedding([0.0, 0.0, 0.0], "Unrelated closing remarks."),
            ),
        ]
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = chunks
        query_vectors = [
            _vector([1.0, 0.0, 0.0]),
            _vector([0.0, 1.0, 0.0]),
            _vector([0.0, 0.0, 1.0]),
        ]

        with (
            patch.object(RAGService, "index_video_transcripts", return_value=chunks),
            patch(
                "app.services.rag_service.embedding_service.generate_embeddings",
                return_value=query_vectors,
            ) as embed_queries,
        ):
            results = RAGService.retrieve_relevant_chunks(
                video_id=8,
                query=query,
                top_k=1,
                db=db,
                search_queries=queries,
                preserve_chronology=True,
            )

        embed_queries.assert_called_once_with([query] + queries)
        self.assertEqual([result["chunk_id"] for result in results], [1, 2, 3])
        self.assertEqual([result["start_time"] for result in results], [0.0, 60.0, 120.0])
        self.assertTrue(all(result["relevance_score"] >= 0.30 for result in results))
        self.assertNotIn("_query_similarities", results[0])

    def test_multi_facet_retrieval_caps_context_at_five_chunks(self):
        chunks = [
            SimpleNamespace(
                id=index,
                video_id=8,
                chunk_index=index,
                start_time=float(index * 30),
                end_time=float(index * 30 + 20),
                timestamp_formatted=f"00:{index:02d}",
                text=f"Evidence for topic {index}.",
                embedding=_stored_embedding([1.0, 0.0], f"Evidence for topic {index}."),
            )
            for index in range(1, 9)
        ]
        facets = [f"Search facet {index}" for index in range(1, 9)]
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = chunks

        with (
            patch.object(RAGService, "index_video_transcripts", return_value=chunks),
            patch(
                "app.services.rag_service.embedding_service.generate_embeddings",
                return_value=[_vector([1.0, 0.0])] * (len(facets) + 1),
            ),
        ):
            results = RAGService.retrieve_relevant_chunks(
                video_id=8,
                query="Main question",
                top_k=5,
                db=db,
                search_queries=facets,
            )

        self.assertEqual(len(results), 5)
        self.assertTrue(all(result["video_id"] == 8 for result in results))

    def test_retrieval_filters_chunks_below_relevance_threshold(self):
        chunk = SimpleNamespace(
            id=5,
            video_id=8,
            chunk_index=1,
            start_time=0.0,
            end_time=20.0,
            timestamp_formatted="00:00 – 00:20",
            text="Unrelated content.",
            embedding=_stored_embedding([0.0, 1.0], "Unrelated content."),
        )
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [chunk]

        with (
            patch.object(RAGService, "index_video_transcripts", return_value=[chunk]),
            patch(
                "app.services.rag_service.embedding_service.generate_embeddings",
                return_value=[_vector([1.0, 0.0])],
            ),
            self.assertLogs("app.services.rag_service", level="INFO") as logs,
        ):
            results = RAGService.retrieve_relevant_chunks(
                video_id=8,
                query="A question with no matching evidence",
                db=db,
            )

        self.assertEqual(results, [])
        log_output = "\n".join(logs.output)
        self.assertIn("video_id=8 indexed=1", log_output)
        self.assertIn("rejected_chunks=1 retained_chunks=0", log_output)
        self.assertIn("semantic_threshold=0.3000", log_output)

    def test_retrieval_uses_lexical_fallback_when_semantic_scores_are_below_threshold(self):
        chunks = [
            SimpleNamespace(
                id=1,
                video_id=8,
                chunk_index=1,
                start_time=105.0,
                end_time=120.0,
                timestamp_formatted="01:45 – 02:00",
                text="The head pointer stores the address of the first node.",
                embedding=_stored_embedding(
                    [0.2, 0.98],
                    "The head pointer stores the address of the first node.",
                ),
            ),
            SimpleNamespace(
                id=2,
                video_id=8,
                chunk_index=2,
                start_time=180.0,
                end_time=200.0,
                timestamp_formatted="03:00 – 03:20",
                text="The lecture then discusses an unrelated topic.",
                embedding=_stored_embedding(
                    [0.1, 0.995],
                    "The lecture then discusses an unrelated topic.",
                ),
            ),
        ]
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = chunks

        with (
            patch.object(RAGService, "index_video_transcripts", return_value=chunks),
            patch(
                "app.services.rag_service.embedding_service.generate_embeddings",
                return_value=[_vector([1.0, 0.0])],
            ),
        ):
            results = RAGService.retrieve_relevant_chunks(
                video_id=8,
                query="Who holds the address of the first node in the list?",
                db=db,
                top_k=1,
            )

        self.assertEqual([result["chunk_id"] for result in results], [1])
        self.assertEqual(results[0]["timestamp_formatted"], "01:45 – 02:00")
        self.assertLess(results[0]["relevance_score"], RAGService.RETRIEVAL_RELEVANCE_THRESHOLD)
        self.assertFalse(any(key.startswith("_") for key in results[0]))

    def test_lexical_fallback_keeps_scores_aligned_when_stored_embedding_is_malformed(self):
        chunks = [
            SimpleNamespace(
                id=1,
                video_id=8,
                chunk_index=1,
                start_time=0.0,
                end_time=20.0,
                timestamp_formatted="00:00 – 00:20",
                text="Unrelated introductory remarks.",
                embedding="{malformed",
            ),
            SimpleNamespace(
                id=2,
                video_id=8,
                chunk_index=2,
                start_time=30.0,
                end_time=50.0,
                timestamp_formatted="00:30 – 00:50",
                text="The head pointer stores the address of the first node.",
                embedding=_stored_embedding(
                    [0.0, 1.0],
                    "The head pointer stores the address of the first node.",
                ),
            ),
        ]
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = chunks

        with (
            patch.object(RAGService, "index_video_transcripts", return_value=chunks),
            patch(
                "app.services.rag_service.embedding_service.generate_embeddings",
                return_value=[_vector([1.0, 0.0])],
            ),
        ):
            results = RAGService.retrieve_relevant_chunks(
                video_id=8,
                query="Who holds the address of the first node in the list?",
                top_k=1,
                db=db,
            )

        self.assertEqual([result["chunk_id"] for result in results], [2])

    def test_lexical_fallback_covers_multiple_facets_in_chronological_order(self):
        query = "How is a node created, linked, and traversed?"
        facets = [
            "How is memory allocated for a node?",
            "How is the next node linked?",
            "What does the temp pointer do while traversing?",
        ]
        chunks = [
            SimpleNamespace(
                id=1,
                video_id=8,
                chunk_index=1,
                start_time=10.0,
                end_time=20.0,
                timestamp_formatted="00:10 – 00:20",
                text="Memory for the node is allocated by calling malloc.",
                embedding=_stored_embedding(
                    [0.2, 0.98],
                    "Memory for the node is allocated by calling malloc.",
                ),
            ),
            SimpleNamespace(
                id=2,
                video_id=8,
                chunk_index=2,
                start_time=30.0,
                end_time=40.0,
                timestamp_formatted="00:30 – 00:40",
                text="The current node's next pointer links to the new node.",
                embedding=_stored_embedding(
                    [0.2, 0.98],
                    "The current node's next pointer links to the new node.",
                ),
            ),
            SimpleNamespace(
                id=3,
                video_id=8,
                chunk_index=3,
                start_time=50.0,
                end_time=60.0,
                timestamp_formatted="00:50 – 01:00",
                text="A temp pointer moves through the list during traversal.",
                embedding=_stored_embedding(
                    [0.2, 0.98],
                    "A temp pointer moves through the list during traversal.",
                ),
            ),
        ]
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = chunks

        with (
            patch.object(RAGService, "index_video_transcripts", return_value=chunks),
            patch(
                "app.services.rag_service.embedding_service.generate_embeddings",
                return_value=[_vector([1.0, 0.0])] * (len(facets) + 1),
            ),
        ):
            results = RAGService.retrieve_relevant_chunks(
                video_id=8,
                query=query,
                db=db,
                top_k=1,
                search_queries=facets,
                preserve_chronology=True,
            )

        self.assertEqual([result["chunk_id"] for result in results], [1, 2, 3])
        self.assertEqual([result["start_time"] for result in results], [10.0, 30.0, 50.0])


def run_chat_endpoint_tests():
    print("=" * 65)
    print("TESTING POST /api/chat & /api/videos/{id}/chunks ENDPOINT LOGIC")
    print("=" * 65)

    db = SessionLocal()

    try:
        video = db.query(Video).filter(Video.title == "Introduction to Machine Learning").first()
        user = db.query(User).first()
        target_id = video.id if video else 1

        # 1. Test GET /api/videos/{id}/chunks
        chunks = asyncio.run(get_video_chunks(video_id=target_id, current_user=user, db=db))
        print(f"GET /api/videos/{target_id}/chunks: Retrieved {len(chunks)} chunks.")
        assert len(chunks) > 0, f"Video {target_id} must have chunks"
        for c in chunks:
            assert hasattr(c, "text") and hasattr(c, "timestamp_formatted")
        print(f"✅ Chunk endpoint returned {len(chunks)} chunks correctly.")

        # 2. Test In-Domain Question via chat endpoint
        req1 = ChatRequest(
            video_id=target_id,
            question="What core principles are introduced at the start of this lecture?",
            top_k=3
        )
        res1 = asyncio.run(chat(request=req1, db=db, current_user=user))
        print(f"\nPOST /api/chat (in-domain question):")
        print(f"  • Answer: {res1.answer}")
        print(f"  • Explanation: {res1.explanation[:80]}...")
        print(f"  • Timestamp: {res1.timestamp}")
        print(f"  • Evidence: {res1.evidence[:65]}...")
        print(f"  • Video Title: {res1.video_title}")
        print(f"  • Found in lecture: {res1.found_in_lecture}")
        print(f"  • Source references count: {len(res1.sources)}")

        assert res1.found_in_lecture is True
        assert len(res1.answer) > 5
        assert len(res1.timestamp) > 0
        assert res1.video_title == "Introduction to Machine Learning"
        assert len(res1.sources) > 0
        print("✅ In-domain question successfully returned grounded response with evidence and sources.")

        # 3. Test Out-of-Domain Question (Requirement 7)
        req2 = ChatRequest(
            video_id=target_id,
            question="How do you bake a chocolate fudge cake at home?",
            top_k=3
        )
        res2 = asyncio.run(chat(request=req2, db=db, current_user=user))
        print(f"\nPOST /api/chat (out-of-domain question):")
        print(f"  • Answer: {res2.answer}")
        print(f"  • Found in lecture: {res2.found_in_lecture}")

        assert res2.found_in_lecture is False
        assert res2.answer == "I couldn't find enough information about that in the video."
        print("✅ Out-of-domain question correctly refused with exact required message.")

        # 4. Test Invalid Video ID -> HTTPException 404
        req_404 = ChatRequest(video_id=99999, question="Hello?")
        try:
            asyncio.run(chat(request=req_404, db=db, current_user=user))
            assert False, "Expected 404 HTTPException"
        except HTTPException as e:
            assert e.status_code == 404
            print("\n✅ Non-existent video correctly raised 404 HTTPException.")

        # 5. Test Empty Question -> HTTPException 400
        req_400 = ChatRequest(video_id=target_id, question="   ")
        try:
            asyncio.run(chat(request=req_400, db=db, current_user=user))
            assert False, "Expected 400 HTTPException"
        except HTTPException as e:
            assert e.status_code in (400, 422)
            print("✅ Empty question correctly raised validation error.")

    finally:
        db.close()

    print("\n" + "=" * 65)
    print("🎉 ALL ENDPOINT TESTS PASSED COMPLETELY!")
    print("=" * 65)


if __name__ == "__main__":
    run_chat_endpoint_tests()
