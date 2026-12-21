import json
import math
import random
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


OPTION_IDS = ("A", "B", "C", "D")
_TIMESTAMP_RE = re.compile(r"^\d+(?::\d{1,2}){1,2}$")


class InvalidQuizResponseError(ValueError):
    """Raised when quiz output cannot be normalized to the API contract."""


class InsufficientQuizContentError(ValueError):
    """Raised when source evidence cannot support unambiguous quiz questions."""


def _clean_string(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def normalize_quiz_timestamp(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise InvalidQuizResponseError("Quiz timestamps must be non-negative times.")
    if isinstance(value, int):
        if value < 0:
            raise InvalidQuizResponseError("Quiz timestamps must be non-negative times.")
        total_seconds = value
    elif isinstance(value, float):
        if not math.isfinite(value) or value < 0:
            raise InvalidQuizResponseError("Quiz timestamps must be non-negative times.")
        total_seconds = int(value + 0.5)
    elif isinstance(value, str):
        timestamp = value.strip()
        if not timestamp:
            return None
        if len(timestamp) > 50:
            raise InvalidQuizResponseError("Quiz timestamps are too long.")
        if _TIMESTAMP_RE.fullmatch(timestamp):
            parts = [int(part) for part in timestamp.split(":")]
            if parts[-1] >= 60 or (len(parts) == 3 and parts[-2] >= 60):
                raise InvalidQuizResponseError("Quiz timestamp fields must be below 60 seconds.")
            normalized = ":".join(f"{part:02d}" for part in parts)
            if len(normalized) > 50:
                raise InvalidQuizResponseError("Quiz timestamps are too long.")
            return normalized
        if re.fullmatch(r"\d+(?:\.\d+)?", timestamp):
            return normalize_quiz_timestamp(float(timestamp))
        raise InvalidQuizResponseError("Quiz timestamps must use MM:SS or HH:MM:SS.")
    else:
        raise InvalidQuizResponseError("Quiz timestamps must be strings or seconds.")

    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        timestamp = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    else:
        timestamp = f"{total_seconds // 60:02d}:{seconds:02d}"
    if len(timestamp) > 50:
        raise InvalidQuizResponseError("Quiz timestamps are too long.")
    return timestamp


def validate_quiz_question(question: Any) -> bool:
    if not isinstance(question, dict):
        return False
    text = question.get("question")
    if not isinstance(text, str) or not text.strip():
        return False

    options = question.get("options")
    if not isinstance(options, list) or len(options) != 4:
        return False

    option_ids = set()
    option_texts = set()
    for option in options:
        if not isinstance(option, dict):
            return False
        option_id = option.get("id")
        option_text = option.get("text")
        if not isinstance(option_id, str) or not isinstance(option_text, str):
            return False
        option_id = option_id.strip().upper()
        option_text = option_text.strip()
        if not option_id or not option_text:
            return False
        option_ids.add(option_id)
        option_texts.add(option_text.casefold())

    answer = question.get("correct_answer")
    return (
        option_ids == set(OPTION_IDS)
        and len(option_texts) == 4
        and isinstance(answer, str)
        and answer.strip().upper() in OPTION_IDS
    )


def _normalize_quiz_question(candidate: Any) -> Dict[str, Any]:
    if not isinstance(candidate, dict):
        raise InvalidQuizResponseError("Each generated quiz question must be an object.")

    question_text = _clean_string(candidate.get("question"))
    if not question_text:
        raise InvalidQuizResponseError("Generated quiz questions must include question text.")

    raw_options = candidate.get("options")
    if not isinstance(raw_options, list) or len(raw_options) != 4:
        raise InvalidQuizResponseError("Generated quiz questions must have exactly four options.")

    options_by_id: Dict[str, str] = {}
    if all(isinstance(option, str) for option in raw_options):
        options_by_id = {
            option_id: option.strip()
            for option_id, option in zip(OPTION_IDS, raw_options)
        }
    else:
        for option in raw_options:
            if not isinstance(option, dict):
                raise InvalidQuizResponseError("Quiz options must be strings or option objects.")
            option_id = option.get("id")
            option_text = option.get("text")
            if not isinstance(option_id, str) or not isinstance(option_text, str):
                raise InvalidQuizResponseError("Quiz option objects require string ids and text.")
            normalized_id = option_id.strip().upper()
            if normalized_id not in OPTION_IDS or normalized_id in options_by_id:
                raise InvalidQuizResponseError("Quiz options must use unique A-D ids.")
            options_by_id[normalized_id] = option_text.strip()
        if set(options_by_id) != set(OPTION_IDS):
            raise InvalidQuizResponseError("Quiz options must include A, B, C, and D.")

    normalized_options = [
        {"id": option_id, "text": options_by_id[option_id]}
        for option_id in OPTION_IDS
    ]
    answer = candidate.get("correct_answer")
    if not isinstance(answer, str):
        raise InvalidQuizResponseError("Quiz correct_answer must identify an option.")
    answer = answer.strip()
    if answer.upper() in OPTION_IDS:
        correct_answer = answer.upper()
    else:
        matching_ids = [
            option_id
            for option_id, option_text in options_by_id.items()
            if option_text.casefold() == answer.casefold()
        ]
        if len(matching_ids) != 1:
            raise InvalidQuizResponseError("Quiz correct_answer must match an option id or text.")
        correct_answer = matching_ids[0]

    explanation = candidate.get("explanation")
    source_transcript = candidate.get("source_transcript")
    question_type = candidate.get("question_type")
    for field_name, field_value in (
        ("explanation", explanation),
        ("source_transcript", source_transcript),
        ("question_type", question_type),
    ):
        if field_value is not None and not isinstance(field_value, str):
            raise InvalidQuizResponseError(f"Quiz {field_name} must be a string or null.")

    timestamp = normalize_quiz_timestamp(candidate.get("timestamp"))
    normalized = {
        "question": question_text,
        "options": normalized_options,
        "correct_answer": correct_answer,
        "explanation": _clean_string(explanation),
        "source_transcript": _clean_string(source_transcript),
        "timestamp": timestamp,
        "question_type": _clean_string(question_type),
    }
    if not validate_quiz_question(normalized):
        raise InvalidQuizResponseError("Generated quiz question does not satisfy the quiz contract.")
    return normalized


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant: {value}")


def _extract_json_value(raw_response: Any) -> Any:
    if isinstance(raw_response, (dict, list)):
        return raw_response
    if not isinstance(raw_response, str):
        raise InvalidQuizResponseError("Quiz response must be JSON text, an object, or an array.")

    response_text = raw_response.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", response_text, re.IGNORECASE | re.DOTALL)
    if fence:
        response_text = fence.group(1).strip()

    decoder = json.JSONDecoder(parse_constant=_reject_json_constant)
    candidates = [response_text]
    candidates.extend(
        response_text[index:]
        for index, character in enumerate(response_text)
        if character in "[{"
    )
    for candidate in candidates:
        try:
            parsed, _ = decoder.raw_decode(candidate)
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, (dict, list)):
            return parsed
    raise InvalidQuizResponseError("Quiz response does not contain a valid JSON object or array.")


def _normalized_evidence_text(text: str) -> str:
    return " ".join(text.split()).casefold()


def normalize_quiz_response(
    raw_response: Any,
    *,
    minimum_questions: int = 1,
    maximum_questions: Optional[int] = None,
    grounding_sources: Optional[Sequence[str]] = None,
    require_grounding: bool = False,
    valid_timestamps: Optional[Sequence[str]] = None,
    require_timestamp: bool = False,
) -> List[Dict[str, Any]]:
    candidate = _extract_json_value(raw_response)
    if isinstance(candidate, dict):
        candidate = candidate.get("questions")
    if not isinstance(candidate, list):
        raise InvalidQuizResponseError("Quiz response must be an array or an object with a questions array.")
    if maximum_questions is not None:
        candidate = candidate[:maximum_questions]
    if not candidate:
        raise InvalidQuizResponseError("Quiz response did not contain any questions.")

    evidence = [
        _normalized_evidence_text(source)
        for source in (grounding_sources or [])
        if isinstance(source, str) and source.strip()
    ]
    allowed_timestamps = set(valid_timestamps or [])
    normalized_questions = []
    seen_questions = set()
    for item in candidate:
        question = _normalize_quiz_question(item)
        question_key = question["question"].casefold()
        if question_key in seen_questions:
            raise InvalidQuizResponseError("Quiz response contains duplicate questions.")
        seen_questions.add(question_key)

        source_quote = question["source_transcript"]
        if require_grounding:
            normalized_quote = _normalized_evidence_text(source_quote or "")
            if not normalized_quote or not any(
                normalized_quote in source_text for source_text in evidence
            ):
                raise InvalidQuizResponseError(
                    "Generated quiz question must cite an exact excerpt from the supplied video evidence."
                )
            timestamp = question["timestamp"]
            if require_timestamp and not timestamp:
                raise InvalidQuizResponseError(
                    "Generated quiz questions must include a source timestamp."
                )
            if timestamp and allowed_timestamps and timestamp not in allowed_timestamps:
                raise InvalidQuizResponseError(
                    "Generated quiz question timestamp is not present in the supplied video evidence."
                )
        normalized_questions.append(question)

    if len(normalized_questions) < minimum_questions:
        raise InvalidQuizResponseError(
            f"Quiz response contained fewer than {minimum_questions} usable questions."
        )
    return normalized_questions


def build_lecture_mcq(
    question_text: str,
    correct_text: str,
    distractors: List[str],
    explanation: str,
    timestamp: str,
    source_transcript: str,
    question_type: str = "conceptual",
) -> Optional[Dict[str, Any]]:
    values = (question_text, correct_text, explanation, timestamp, source_transcript, question_type)
    if not all(isinstance(value, str) for value in values):
        return None
    if not isinstance(distractors, list) or len(distractors) < 3:
        return None

    correct = correct_text.strip()
    if not correct:
        return None
    seen = {correct.casefold()}
    valid_distractors = []
    for distractor in distractors:
        if not isinstance(distractor, str):
            continue
        cleaned = distractor.strip()
        if cleaned and cleaned.casefold() not in seen:
            seen.add(cleaned.casefold())
            valid_distractors.append(cleaned)
        if len(valid_distractors) == 3:
            break
    if len(valid_distractors) != 3:
        return None

    choices: List[Tuple[str, bool]] = [(correct, True)] + [
        (distractor, False) for distractor in valid_distractors
    ]
    random.shuffle(choices)
    options = [
        {"id": option_id, "text": text}
        for option_id, (text, _) in zip(OPTION_IDS, choices)
    ]
    correct_answer = OPTION_IDS[next(index for index, (_, is_correct) in enumerate(choices) if is_correct)]
    question = {
        "question": question_text.strip(),
        "options": options,
        "correct_answer": correct_answer,
        "explanation": explanation.strip(),
        "timestamp": timestamp.strip() or None,
        "source_transcript": source_transcript.strip(),
        "question_type": question_type.strip() or None,
    }
    return question if validate_quiz_question(question) else None


def _source_records(
    transcripts: Any,
    frames: Any,
) -> List[Dict[str, str]]:
    from app.utils.ffmpeg import format_seconds

    records: List[Dict[str, str]] = []
    seen = set()

    for transcript in transcripts if isinstance(transcripts, list) else []:
        if not isinstance(transcript, dict):
            continue
        text = _clean_string(transcript.get("text"))
        if not text:
            continue
        timestamp = None
        formatted = transcript.get("timestamp_formatted")
        if isinstance(formatted, str) and formatted.strip():
            try:
                timestamp = normalize_quiz_timestamp(formatted)
            except InvalidQuizResponseError:
                timestamp = None
        if not timestamp:
            try:
                start_time = transcript.get("start_time")
                if isinstance(start_time, (int, float)) and not isinstance(start_time, bool):
                    timestamp = normalize_quiz_timestamp(format_seconds(start_time))
            except (TypeError, ValueError, OverflowError, InvalidQuizResponseError):
                timestamp = None
        if not timestamp:
            continue
        key = (timestamp, _normalized_evidence_text(text))
        if key in seen:
            continue
        seen.add(key)
        records.append({"text": text, "timestamp": timestamp, "kind": "transcript"})

    for frame in frames if isinstance(frames, list) else []:
        if not isinstance(frame, dict):
            continue
        description = _clean_string(frame.get("visual_description"))
        ocr_text = _clean_string(frame.get("ocr_text"))
        text = "\n".join(part for part in (description, ocr_text) if part)
        if not text:
            continue
        timestamp = None
        formatted = frame.get("timestamp_formatted")
        if isinstance(formatted, str) and formatted.strip():
            try:
                timestamp = normalize_quiz_timestamp(formatted)
            except InvalidQuizResponseError:
                timestamp = None
        if not timestamp:
            try:
                raw_timestamp = frame.get("timestamp")
                if isinstance(raw_timestamp, (int, float)) and not isinstance(raw_timestamp, bool):
                    timestamp = normalize_quiz_timestamp(format_seconds(raw_timestamp))
            except (TypeError, ValueError, OverflowError, InvalidQuizResponseError):
                timestamp = None
        if not timestamp:
            continue
        key = (timestamp, _normalized_evidence_text(text))
        if key in seen:
            continue
        seen.add(key)
        records.append({"text": text, "timestamp": timestamp, "kind": "frame"})

    return records


def _answer_excerpt(text: str, limit: int = 180) -> Optional[str]:
    sentence_match = re.search(r"^.*?[.!?](?:\s|$)", text, re.DOTALL)
    sentence = sentence_match.group(0).strip() if sentence_match else text.strip()
    if len(sentence) > limit:
        sentence = sentence[: limit - 3].rsplit(" ", 1)[0].rstrip(" ,;:")
    return sentence if len(sentence) >= 20 else None


def generate_grounded_heuristic_quizzes(
    transcripts: List[Dict[str, Any]],
    video_title: str,
    num_questions: int = 5,
    frames: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if isinstance(num_questions, bool) or not isinstance(num_questions, int) or num_questions < 1:
        raise ValueError("num_questions must be a positive integer.")

    records = _source_records(transcripts, frames)
    candidates = []
    seen_excerpts = set()
    for record in records:
        excerpt = _answer_excerpt(record["text"])
        if not excerpt:
            continue
        normalized = _normalized_evidence_text(excerpt)
        if normalized in seen_excerpts:
            continue
        seen_excerpts.add(normalized)
        candidates.append({**record, "excerpt": excerpt})

    if len(candidates) < 4:
        raise InsufficientQuizContentError(
            "There is not enough distinct, timestamped transcript or slide evidence to generate a grounded quiz."
        )

    title = _clean_string(video_title) or "this video"
    results = []
    for target in candidates:
        if len(results) >= num_questions:
            break
        distractors = [
            candidate["excerpt"]
            for candidate in candidates
            if candidate["timestamp"] != target["timestamp"]
            and candidate["excerpt"].casefold() != target["excerpt"].casefold()
        ]
        if len(distractors) < 3:
            continue
        timestamp = target["timestamp"]
        if target["kind"] == "frame":
            question_text = f"In {title} at [{timestamp}], which information is shown?"
            question_type = "diagram_based"
        else:
            question_text = f"In {title} at [{timestamp}], which statement is recorded?"
            question_type = "conceptual"
        question = build_lecture_mcq(
            question_text=question_text,
            correct_text=target["excerpt"],
            distractors=distractors,
            explanation=f"The source evidence recorded at [{timestamp}] contains this statement.",
            timestamp=timestamp,
            source_transcript=target["text"],
            question_type=question_type,
        )
        if question:
            results.append(question)

    if not results:
        raise InsufficientQuizContentError(
            "There is not enough distinct, timestamped transcript or slide evidence to generate a grounded quiz."
        )
    return results
