import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.ai_service import CloudAIService


def test_validate_study_notes_accepts_wrapped_notes_object():
    service = CloudAIService()
    wrapped = {
        "notes": [
            {
                "title": "Introduction to Stacks",
                "section_key": "important_concepts",
                "description": "A stack is a LIFO linear data structure.",
                "items": ["Push adds to top", "Pop removes from top"],
            }
        ]
    }
    validated, error = service._validate_study_notes_candidate(wrapped, set())
    assert error is None
    assert len(validated) == 1
    assert validated[0]["title"] == "Introduction to Stacks"


def test_validate_study_notes_rejects_empty_and_invalid_structures():
    service = CloudAIService()
    _, err_empty = service._validate_study_notes_candidate([], set())
    assert err_empty is not None

    _, err_missing_title = service._validate_study_notes_candidate(
        [{"section_key": "important_concepts", "description": "No title"}], set()
    )
    assert err_missing_title is not None
