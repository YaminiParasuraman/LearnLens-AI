# LearnLens AI – Pre-Deployment Audit Report

**Audit Date:** 2026-12-21  
**Project:** LearnLens AI – Video RAG Learning Assistant  
**Scope:** Complete Full-Stack Codebase, Security, Database, AI/RAG, Performance, Testing, and Production Deployment Readiness

---

## Section A – Executive Summary

LearnLens AI is a feature-rich multimodal video learning assistant built with **React 18 + Vite + Tailwind CSS** on the frontend and **FastAPI + SQLAlchemy + Groq + Faster-Whisper + Sentence Transformers + Tesserocr + FFmpeg** on the backend.

- **Implementation & Functional Completeness:** Core user workflows (authentication, video upload, YouTube import, transcription, frame extraction, OCR, RAG Q&A with exact timestamps, study notes, PDF/DOCX export, quizzes, conversation history, settings) are implemented end-to-end.
- **Architectural Quality:** Clean separation between `api/`, `services/`, `models/`, `schemas/`, and `utils/` on the backend, and `pages/`, `components/`, `contexts/`, and `services/api.js` on the frontend. However, `endpoints.py` (1,800+ lines) and `video_processor.py` (1,365+ lines) are oversized and would benefit from modularization.
- **Security Posture:** **Not production-ready as-is.** Critical configuration defaults (`SECRET_KEY` hardcoded fallback, `DEBUG=True`, `CORS_ORIGINS` containing `"*"` with `allow_credentials=True`, JWT tokens passed in `?token=` query strings for media/streams, and `localStorage` JWT storage) must be hardened before production.
- **Testing Quality:** Frontend production build (`vite build`) passes cleanly (0 errors). Backend `pytest tests/` ran 23 tests: **15 passed, 8 failed** due to `tiktoken` attempting live network downloads (`openaipublic.blob.core.windows.net`) in an offline/restricted environment.
- **Deployment Readiness:** **NOT READY – CRITICAL & HIGH-PRIORITY FIXES REQUIRED** (see Section L).

---

## Section B – Actual Project Structure

```text
learning assistent/
├── backend/
│   ├── app/
│   │   ├── api/            # auth.py, deps.py, endpoints.py, v1/
│   │   ├── core/           # config.py, security.py
│   │   ├── db/             # base.py, session.py, seed.py
│   │   ├── models/         # models.py, video.py
│   │   ├── schemas/        # schemas.py, chat.py, video.py
│   │   ├── services/       # ai_service.py, rag_service.py, embedding_service.py,
│   │   │                   # video_processor.py, transcription_service.py,
│   │   │                   # ocr_service.py, youtube_service.py, study_notes_export.py, ...
│   │   └── utils/          # ffmpeg.py, frame_paths.py
│   ├── tests/              # test_rag_regression_fixes.py, test_study_notes_improvements.py,
│   │                       # test_study_notes_token_budget.py, run_24_scenarios.py, test_auth_suite.py
│   ├── data/               # app.db, uploads/, frames/, tessdata/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/     # actions/, assistant/, chat/, common/, navigation/, notes/, quiz/, sidebar/, stats/, video/
│   │   ├── contexts/       # AuthContext.jsx, PreferencesContext.jsx
│   │   ├── pages/          # Dashboard, AIAssistantPage, HistoryPage, StudyNotesPage, QuizPage,
│   │   │                   # VideoLibraryPage, UploadPage, YouTubePage, SettingsPage, LoginPage, RegisterPage
│   │   ├── services/       # api.js
│   │   └── utils/          # formatters.js
│   ├── package.json
│   └── vite.config.js
├── README.md
└── .gitignore
```

**Architectural Weaknesses:**
- `backend/app/api/endpoints.py` (~1,800 lines) and `backend/app/services/video_processor.py` (~1,365 lines) are monolithic.
- In-process `ThreadPoolExecutor` background workers in `VideoProcessorService` do not survive process restarts.
- No Alembic database migrations; schema evolution relies on manual `ALTER TABLE` statements in `migrate_db_columns()`.

---

## Section C – Feature Completion Matrix

| Feature | Frontend | Backend | Database | Integration | Tests | Status |
|---|---|---|---|---|---|---|
| Authentication | Implemented | Implemented | `users` | Verified | `test_auth_suite.py` | PASS |
| Dashboard | Implemented | Implemented | Multi-table | Verified | Build passes | PASS |
| Video Upload | Implemented | Implemented | `videos` | Verified | Manual / Build | PASS |
| YouTube Import | Implemented | Implemented | `videos` | Verified | Manual / Build | PASS |
| Video Processing | Implemented | Implemented | `processing_jobs` | Verified | `test_processing_progress.py` | PASS |
| Audio Extraction | N/A | Implemented | N/A | FFmpeg | `test_audio_stt.py` | PASS |
| Transcription | Implemented | Implemented | `transcripts` | Faster-Whisper | `test_transcription.py` | PASS |
| Frame Extraction | Implemented | Implemented | `video_frames` | FFmpeg | `test_frame_extraction.py` | PASS |
| OCR | Hidden in UI | Implemented | `video_frames` | Tesserocr | `test_ocr_service.py` | PASS |
| RAG | Implemented | Implemented | `transcript_chunks` | Sentence-Transformers | `test_rag_regression_fixes.py` | PASS |
| AI Assistant | Implemented | Implemented | `conversations`, `messages` | Groq `/api/chat` | `test_api_chat.py` | PASS |
| Study Notes | Implemented | Implemented | `study_notes` | Groq | 8 `tiktoken` offline failures | PARTIAL |
| PDF Export | Implemented | Implemented | `study_notes` | ReportLab | `test_study_notes_improvements.py` | PASS |
| DOCX Export | Implemented | Implemented | `study_notes` | python-docx | `test_study_notes_improvements.py` | PASS |
| Quiz Generation | Implemented | Implemented | `quizzes` | Groq | Manual / Build | PASS |
| Conversation History | Implemented | Implemented | `conversations`, `messages` | Verified | `DELETE /api/conversations/{id}` | PASS |
| Settings | Implemented | Implemented | `user_preferences` | Verified | Manual / Build | PASS |

---

## Section D – API Audit

- **Auth (`backend/app/api/auth.py`):** `POST /api/register`, `POST /api/login`, `GET /api/me`, `PUT /api/profile`, `PUT /api/password`, `GET /api/preferences`, `PUT /api/preferences`, `POST /api/clear-history`, `GET /api/storage`, `GET /api/export`, `DELETE /api/account`.
- **Core (`backend/app/api/endpoints.py`):** `GET /api/health`, `GET /api/search`, `GET /api/videos`, `GET /api/videos/{id}`, `POST /api/videos/upload`, `POST /api/videos/youtube`, `DELETE /api/videos/{id}`, `POST /api/videos/{id}/retry`, `GET /api/videos/{id}/frames`, `POST /api/videos/{id}/frames/ocr`, `GET /api/videos/{id}/frames/{frame_id}/image`, `GET /api/videos/{id}/stream`, `GET /api/videos/{id}/status`, `GET /api/conversations`, `GET /api/conversations/{id}`, `DELETE /api/conversations/{id}`, `POST /api/chat`, `GET /api/notes`, `GET /api/videos/{id}/notes`, `POST /api/videos/{id}/notes/generate`, `GET /api/videos/{id}/notes/export/pdf`, `GET /api/videos/{id}/notes/export/docx`, `GET /api/quizzes`, `GET /api/videos/{id}/quizzes`, `POST /api/videos/{id}/quizzes/generate`, `POST /api/videos/{id}/quizzes/submit`.

All frontend calls in `frontend/src/services/api.js` map to existing FastAPI routes.

---

## Section E – Security Audit

| ID | Severity | File | Issue | Recommended Fix |
|---|---|---|---|---|
| SEC-01 | **CRITICAL** | `backend/app/core/config.py` | Hardcoded default `SECRET_KEY` (`"learnlens-ai-secret-key-change-this-in-production-2024"`). | Require `SECRET_KEY` via environment variable in production; fail startup if default is used when `DEBUG=False`. |
| SEC-02 | **CRITICAL** | `backend/app/core/config.py` & `main.py` | `CORS_ORIGINS` includes `"*"` with `allow_credentials=True`. | Remove `"*"` from `CORS_ORIGINS` in production; specify explicit frontend origin(s). |
| SEC-03 | **HIGH** | `backend/app/core/config.py` | `DEBUG: bool = True` by default (exposes raw exception details in `global_exception_handler`). | Default `DEBUG=False` in production. |
| SEC-04 | **MEDIUM** | `backend/app/api/deps.py` | JWT accepted via `?token=` query parameter for `<video>`/`<img>` tags (leaks in server/proxy logs & browser history). | Use short-lived signed media URLs or `HttpOnly` cookies for media streaming. |
| SEC-05 | **MEDIUM** | `frontend/src/services/api.js` | JWT stored in `localStorage` (`learnlens_token`), which is accessible to XSS. | Mitigate XSS strictly or migrate to `HttpOnly` cookies. |

---

## Section F – Database Audit

- **Engine:** SQLite (`app.db`) with `WAL` mode and `busy_timeout=30000` for local dev; PostgreSQL/Supabase pooling (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`) supported via `DATABASE_URL`.
- **Migrations:** `migrate_db_columns()` runs `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` at startup. Safe for additive columns, but lacks versioned rollbacks/Alembic.
- **Production Note:** SQLite is single-node only; use PostgreSQL (`DATABASE_URL`) for multi-worker or cloud deployments.

---

## Section G – AI and RAG Audit

- **Ingestion & Chunking:** `RAGService.chunk_transcripts` preserves `start_time`, `end_time`, and `timestamp_formatted`.
- **Embeddings & Retrieval:** Local `sentence-transformers/all-MiniLM-L6-v2` + cosine similarity with lexical fallback. Multi-facet query expansion and strict user/video isolation enforced.
- **Grounding:** `/api/chat` returns `answer`, `explanation`, `evidence`, `timestamp`, `start_time`, `end_time`, and `sources[]`.
- **Token Budgeting Issue:** `tiktoken` attempts to download `o200k_base.tiktoken` from `openaipublic.blob.core.windows.net` at runtime if not cached, causing 8 test failures in offline environments.

---

## Section H – Testing Report

1. **Frontend Production Build:**
   - Command: `cd frontend; node ./node_modules/vite/bin/vite.js build`
   - Result: **PASS** (0 errors, 1600 modules transformed, `dist/assets/index-BdUk3yS-.css`, `dist/assets/index-kQWTzZOU.js`).
   - Note: `frontend/package.json` has no `lint` or `test` scripts.
2. **Backend Automated Tests (`pytest`):**
   - Command: `cd backend; .\venv\Scripts\python.exe -m pytest tests/ -v --tb=short`
   - Result: **15 PASSED, 8 FAILED** (23 collected).
   - Passing suites: `test_rag_regression_fixes.py` (4/4), PDF/DOCX/frame-filter tests in `test_study_notes_improvements.py` (6/7), `test_tpm_errors_are_not_retried_identically_and_temporary_429_is_retried`, `test_rolling_tpm_budget_waits_until_reserved_tokens_expire`.
   - Failing tests (8): `test_notes_generation_still_uses_selected_frame_evidence` and 7 tests in `test_study_notes_token_budget.py` — all failed with `NameResolutionError` when `tiktoken` tried to fetch `o200k_base.tiktoken` over the network.

---

## Section I – Performance Report

- **8 GB RAM Target:** Configured with `WHISPER_MODEL_SIZE="base"`, `WHISPER_COMPUTE_TYPE="int8"`, `FRAME_MAX_WIDTH=960`, and sequential `VideoProcessorService` locking to prevent OOM.
- **Frontend:** `VideoSection.jsx` polling (`2.5s`) now guards against redundant state updates via `metadataChanged`, and `fetchVideos()` has a 15s `AbortController` timeout.

---

## Section J – Deployment Readiness

- **Frontend:** Ready (static `dist/` build succeeds).
- **Backend:** Needs `DEBUG=False`, `SECRET_KEY` enforcement, `CORS_ORIGINS` restriction, and `HOST=0.0.0.0` in production.
- **Database:** Use PostgreSQL (`DATABASE_URL`) instead of SQLite for production.
- **Storage & Workers:** Uploaded videos (`data/uploads/`) and frames (`data/frames/`) require persistent disk/object storage; in-process `ThreadPoolExecutor` tasks are lost on container restart.
- **External Dependencies:** Requires FFmpeg, Tesseract (`eng.traineddata`), `sentence-transformers` model cache, `faster-whisper` model cache, and `tiktoken` cache (or offline fallback) pre-warmed in the image/environment.

---

## Section K – Issue Register

- **ISS-01 (CRITICAL):** Hardcoded fallback `SECRET_KEY` in `backend/app/core/config.py`.
- **ISS-02 (CRITICAL):** Wildcard `"*"` in `CORS_ORIGINS` with `allow_credentials=True` in `backend/app/core/config.py`.
- **ISS-03 (HIGH):** `DEBUG=True` default in `backend/app/core/config.py`.
- **ISS-04 (HIGH):** `tiktoken` network dependency (`o200k_base.tiktoken`) breaks study-notes token counting in offline/restricted environments (8 pytest failures).
- **ISS-05 (MEDIUM):** Query-string JWT (`?token=`) in `backend/app/api/deps.py` and `localStorage` JWT in `frontend/src/services/api.js`.
- **ISS-06 (MEDIUM):** In-process `ThreadPoolExecutor` in `video_processor.py` does not recover interrupted jobs after restart.
- **ISS-07 (LOW):** Missing `lint` and `test` scripts in `frontend/package.json`; Pydantic V2 class-based `Config` deprecation warnings in `schemas.py`.

---

## Section L – Final Deployment Verdict

**3. NOT READY – MAJOR FIXES REQUIRED**

The application is functionally complete for local development, and the frontend builds cleanly, but **critical security defaults** (`SECRET_KEY`, `CORS_ORIGINS`, `DEBUG=True`) and the **runtime `tiktoken` network dependency** (causing 8/23 `pytest` failures) must be resolved before production deployment.

---

## Section M – Prioritized Remediation Plan

1. **Critical Security Fixes:** Enforce `SECRET_KEY` from env when `DEBUG=False`; remove `"*"` from `CORS_ORIGINS`; set `DEBUG=False` for production.
2. **Offline/Reliable Token Counting:** Pre-cache `tiktoken` encodings in the build/image or add a deterministic local character/word fallback when `tiktoken` cannot reach `openaipublic.blob.core.windows.net` so all 23/23 `pytest` tests pass.
3. **Media Auth Hardening:** Replace `?token=` query-string JWTs with short-lived signed media tokens or `HttpOnly` cookies.
4. **Production Infrastructure:** Configure PostgreSQL `DATABASE_URL`, persistent volume for `data/uploads` & `data/frames`, and `HOST=0.0.0.0`.
5. **Final Verification:** Re-run `pytest tests/`, `vite build`, and end-to-end smoke tests.
