# Quiz Generation Fix Report

## Summary

Quiz generation now validates and normalizes provider output before saving it, uses a response format compatible with the selected Groq model, and falls back only to extractive questions supported by timestamped transcript or slide evidence. When the evidence is insufficient, the API returns a clear 422 response instead of inventing questions or raising a `NoneType` error.

## Root causes addressed

- The heuristic generator tested for topic words inside `visual_description` without checking for `None`, reproducing `TypeError: argument of type 'NoneType' is not iterable`.
- The Groq prompt requested a top-level JSON array while generation defaulted to Groq's JSON-object response mode.
- The old fallback included hard-coded claims, made-up distractors, and assumed transcript/frame fields always had expected types.
- Quiz rows were deleted before generated questions were validated, and persistence failures did not explicitly roll back.

## Changes

- Replaced the topic-specific fallback with source-extractive questions. It safely handles missing or incorrectly typed transcript/frame fields, uses OCR when a frame description is absent, and requires at least four distinct timestamped evidence items to produce an unambiguous fallback.
- Added centralized quiz parsing and normalization for wrapped/fenced JSON, object-wrapped question arrays, legacy arrays, string/object options, optional fields, and validated timestamps. Provider-generated citations must exactly match supplied evidence, and timestamps must correspond to the supplied video.
- Changed the prompt to request `{"questions": [...]}`. The documented Groq GPT-OSS models use strict JSON Schema; other configured models use JSON-object mode. Existing bounded provider retries and text-mode compatibility fallback remain in place.
- Sized quiz completion budgets by requested question count. GPT-OSS requests use low reasoning effort and start at `4,096 + 2,048` tokens per requested question, capped at the documented 65,536-token model maximum. An explicit truncation triggers one retry at that maximum; if it still truncates, generation falls back to the grounded local path instead of returning a 502.
- Updated the API to accept frame-only evidence, reject question counts outside 1-20, return controlled errors for insufficient evidence or invalid model output, and validate all questions before replacing saved rows. Database write failures trigger rollback.
- Added backend and browser regression coverage for the original null-description input, malformed/legacy provider responses, frame-only generation, insufficient content, quiz replacement rollback, and frontend error/success rendering.

## Verification

- `backend\venv\Scripts\python.exe -m pytest tests\test_quiz_generation.py -q` — **21 passed**.
- Focused existing quiz service tests in `backend\test_api_chat.py` — **2 passed**.
- Focused Playwright quiz flow — **1 passed**. It verifies the insufficient-evidence message, retry availability, and rendering a successful generated quiz.
- `npm run build` — **passed**.
- Pylance syntax checks for the modified backend Python files — **no syntax errors**.
- No live Groq request was made; model responses were mocked, so provider credentials and API availability were not exercised.

## Remaining test-suite note

The combined legacy `test_api_chat.py` run reported 16 failures in existing chat/RAG behavior and a mixed Study Notes/Quiz test that fails first on its Study Notes frame-sampling assertion. The new quiz regression module and the focused existing quiz service tests pass. Those unrelated chat/RAG/Study Notes failures were not changed as part of this fix.

## Groq reference

Groq Structured Outputs documentation: https://console.groq.com/docs/structured-outputs  
Groq GPT-OSS completion limits and reasoning controls: https://console.groq.com/docs/model/openai/gpt-oss-120b and https://console.groq.com/docs/api-reference#chat-create
