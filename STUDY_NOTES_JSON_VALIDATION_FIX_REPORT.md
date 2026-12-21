# Study Notes JSON Validation Fix Report

## 1. Exact Root Cause
`Groq JSON response failed validation (operation=Study notes, model=openai/gpt-oss-120b, valid_json=True)` occurred because `openai/gpt-oss-120b` returned valid JSON wrapped in an object (e.g., `{"notes": [...]}` / `{"study_notes": [...]}`) rather than a bare top-level JSON array `[...]`.
`_validate_study_notes_candidate()` in `backend/app/services/ai_service.py` previously rejected any non-`list` root immediately with `"Expected a non-empty JSON array of study-note objects."`, causing `valid_notes_response` to return `False` even when all note items inside were valid.

## 2. Changes Implemented
- **`backend/app/services/ai_service.py`** (`_validate_study_notes_candidate`, line 3298):
  - Safely unwraps `dict` responses containing `"notes"`, `"study_notes"`, `"sections"`, `"items"`, or `"data"` lists (or wraps a single note object with `"title"` into `[candidate]`) before validating every item against `GeneratedStudyNote.model_validate(item)`.
- **`backend/tests/test_study_notes_json_validation.py`** (new):
  - Added regression tests reproducing the `valid_json=True` wrapped-object validation failure (`{"notes": [...]}`) and verifying that empty/invalid structures are still rejected.

## 3. Verification
- **Backend Test Suite**: `cd "backend"; .\venv\Scripts\python.exe -m pytest tests/ -v --tb=short 2>&1`
  - **61 passed, 0 failed**.
- **Live Groq Integration**: Not executed in this automated run (requires live `GROQ_API_KEY` in `backend/.env`).
