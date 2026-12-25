import pytest

from app.services.ai_service import (
    _deterministic_verification,
    _parse_json_object,
)


def test_parse_json_object_from_markdown_fence():
    raw = '```json\n{"standalone_question":"What is X?","question_parts":["What is X?"]}\n```'
    parsed = _parse_json_object(raw)
    assert parsed["standalone_question"] == "What is X?"


def test_parse_json_object_extracts_object_from_extra_text():
    raw = 'Here is the result: {"supported_points":[],"part_coverage":[]}'
    parsed = _parse_json_object(raw)
    assert parsed["supported_points"] == []


def test_deterministic_verification_accepts_relevant_evidence():
    sources = {
        "segment_1": {
            "text": "Linear regression predicts a continuous output by fitting a line to observations.",
            "timestamp": "01:10",
            "start_time": 70,
            "end_time": 95,
        }
    }
    result = _deterministic_verification(
        ["How does linear regression predict an output?"],
        sources,
    )
    assert result["part_coverage"][0]["status"] == "supported"
    assert result["supported_points"]
    assert result["supported_points"][0]["source_id"] == "segment_1"


def test_deterministic_verification_marks_unrelated_evidence_partial():
    sources = {
        "segment_1": {
            "text": "The lecture begins with definitions of supervised and unsupervised learning.",
            "timestamp": "00:20",
            "start_time": 20,
            "end_time": 35,
        }
    }
    result = _deterministic_verification(
        ["What is the derivative of sine at zero?"],
        sources,
    )
    assert result["part_coverage"][0]["status"] == "unsupported"
    assert not result["supported_points"]
