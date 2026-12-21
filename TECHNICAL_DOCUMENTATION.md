# LearnLens AI — Technical Documentation

## 1. Purpose and Scope

LearnLens AI is a video-based learning application. It imports uploaded lecture
files or YouTube URLs, extracts transcript and frame evidence, and provides
grounded question answering, study notes, quizzes, and conversation history.

This document describes the current implementation in this repository. It is
intended for developers running, maintaining, or extending the application.
For a quick feature overview, see [README.md](./README.md).

## 2. System Architecture

```text
Browser
  React 18 + Vite
       │ JSON, multipart uploads, media requests
       ▼
  FastAPI application (/api)
       ├── SQLAlchemy ── SQLite only
       ├── Local files ── uploads, extracted frames, temporary media
       ├── In-process worker pools ── video and frame processing
       ├── FFmpeg / FFprobe ── audio extraction, frame sampling, probing
       ├── Faster-Whisper ── local speech recognition (default)
       ├── Sentence Transformers ── local text embeddings
       ├── Tesseract ── frame OCR
       └── Groq ── language generation when configured
```

The frontend is a React single-page application. Navigation is managed by
application state in `frontend/src/App.jsx`; it does not use a URL-based router.
Vite serves the frontend on port 5173 and proxies `/api` requests to the backend
on port 8000 during development.

The backend application is defined in `backend/app/main.py`. The active API
routers are mounted below `/api`. At startup, the application creates missing
tables, applies the repository's additive database migrations, optionally seeds
an empty database, and starts the video-processing service. Shutdown drains its
worker pools and releases OCR and database resources.

## 3. Repository Map

| Path | Responsibility |
|---|---|
| `frontend/src/App.jsx` | Authenticated application shell, page navigation, global layout |
| `frontend/src/pages/` | Dashboard, upload, YouTube, assistant, notes, quiz, history, settings |
| `frontend/src/components/` | Reusable navigation, quiz, video, assistant, and notes UI |
| `frontend/src/contexts/AuthContext.jsx` | Login state and browser token persistence |
| `frontend/src/contexts/PreferencesContext.jsx` | Theme, appearance, and user preferences |
| `frontend/src/services/api.js` | REST requests, auth headers, and in-browser data-change events |
| `backend/app/main.py` | FastAPI app, lifecycle, CORS, error handling, router registration |
| `backend/app/api/routers/` | Feature routers for auth, videos, YouTube, transcripts, quizzes, notes, chat, exports, and health |
| `backend/app/api/routers/router.py` | Aggregates feature routers below the `/api` prefix |
| `backend/app/api/endpoints.py` | Compatibility exports for code that imported the former monolithic router |
| `backend/app/api/ownership.py` | Shared per-user video ownership check used by feature routers |
| `backend/app/api/deps.py` | Database and current-user request dependencies |
| `backend/app/core/config.py` | Environment-based runtime settings |
| `backend/app/core/security.py` | Password hashing and signed JWT helpers |
| `backend/app/models/models.py` | SQLAlchemy persistence models and relationships |
| `backend/app/schemas/` | API request and response schemas |
| `backend/app/services/video_processor.py` | Background video processing and task/status management |
| `backend/app/services/rag_service.py` | Transcript chunking, indexing, retrieval, and RAG orchestration |
| `backend/app/services/ai_service.py` | Groq-backed generation, prompts, and study-tool generation |
| `backend/app/services/transcription_service.py` | Local/cloud/fallback speech-to-text |
| `backend/app/services/embedding_service.py` | Local embedding model, vector validation, serialization, cache |
| `backend/app/services/ocr_service.py` | Tesseract OCR |
| `backend/app/services/youtube_service.py` | YouTube IDs, metadata, captions, and yt-dlp downloads |
| `backend/app/utils/ffmpeg.py` | FFmpeg/FFprobe subprocesses, audio and frame extraction |
| `backend/data/` | Default local database, upload, frame, and OCR-data location |

## 4. Video Ingestion and Processing

### 4.1 Entry points

- `POST /api/videos/upload` accepts an uploaded video file.
- `POST /api/videos/youtube` registers a YouTube URL.
- Both create a video record and queue processing.
- `POST /api/videos/{video_id}/retry` requeues a failed or incomplete video.

Uploaded file extensions are restricted to MP4, MOV, WEBM, and M4V by default.
The default upload limit is 100 MiB. YouTube records retain their source URL;
downloaded media used for extraction is temporary.

### 4.2 Processing stages

1. A `ProcessingJob` record is created or updated with its stage, progress,
   heartbeat, elapsed time, and error state.
2. The processor determines whether the source is a local upload or YouTube.
3. For an uploaded file, FFmpeg extracts audio and samples frames. For YouTube,
   the application first tries available captions; if none are available, it
   attempts an audio download and transcription. A low-resolution video stream
   is downloaded separately for frame extraction.
4. Transcript segments, timestamps, and source type are stored in the database.
5. Transcript segments are grouped into overlapping timestamped chunks and
   embedded locally.
6. Extracted frames and their metadata are persisted. Frame indexing can add
   OCR text, local visual descriptions, and visual embeddings.
7. Finalization marks a video `Completed` only if transcript segments, transcript
   embeddings/chunks, and frame records exist and their required resource
   statuses are ready. Missing required resources leave the video failed, with
   an explanatory error.

Video processing runs inside the backend process: a single-worker executor
serializes full-video jobs, and a separate two-worker executor handles resource
tasks such as frame processing. In-memory guards prevent duplicate work for the
same video within that running process. Job and resource statuses are also
stored in the database for API reporting.

OCR and visual descriptions are tracked separately from the required
transcript/frame completion gate. A video can have frames while an optional
frame OCR or description task reports a failure; check each resource status
when diagnosing incomplete visual indexing.

### 4.3 Transcript and frame extraction details

- FFmpeg is invoked as a subprocess; frame extraction isolates the process,
  applies a bounded timeout, cleans up timed-out processes, and retries
  recognized interruptions or incomplete output once.
- Generated JPEGs are validated before persistence. Valid partial frames are
  retained for metadata persistence if extraction ultimately fails.
- YouTube captions are preferred when accessible. Audio transcription is the
  fallback when captions are unavailable.
- Local Faster-Whisper is enabled by default and configured for CPU/INT8. If it
  fails or yields no segments, configured cloud speech providers may be used.
- **Important current behavior:** if no usable speech provider is available,
  some transcription paths can return synthetic fallback segments. These are
  not a verified transcript; configure and validate a real speech-to-text
  provider for production use.

## 5. Retrieval-Augmented Question Answering

1. The authenticated chat endpoint verifies ownership of the requested video.
2. The RAG service interprets the question and retrieves relevant transcript
   chunks using locally stored embeddings and lexical relevance.
3. It also searches indexed frames for relevant visual evidence.
4. The AI service builds a response from the available lecture evidence and
   returns answer/evidence information, including timestamps where available.
5. The conversation and messages are persisted for later history retrieval.

Text embeddings use `sentence-transformers/all-MiniLM-L6-v2` locally. The model
is loaded on CPU from the local model cache, produces normalized
384-dimensional vectors, and vectors are stored as serialized JSON in the
database; no separate vector database is required. Ensure the model is cached
before running in an offline environment. Retrieval combines transcript
evidence with frame evidence when available. Groq is used for language
generation when an API key is configured.

## 6. Study Features

- **Study notes:** generated from transcript and selected visual evidence, saved
  as structured note records, and exportable as PDF or DOCX.
- **Quizzes:** generated questions and answer options are persisted. Submission
  is evaluated against the stored correct answer and returns per-question
  correctness, selected option, correct option, and explanation.
- **Conversation history:** conversation and message records are associated
  with both the user and video.

These features use the same video ownership checks and database session
dependencies as the rest of the authenticated API.

## 7. Data Model and Storage

| Entity | Purpose |
|---|---|
| `User` | Account, password hash, profile, and serialized preferences |
| `Video` | Source, owner, processing status, and resource-specific statuses |
| `Transcript` | Timestamped transcript segments and source type |
| `TranscriptChunk` | Indexed transcript text, time range, and embedding |
| `VideoFrame` | Frame timestamp/path, OCR, description, and visual embedding |
| `ProcessingJob` | Processing stage, status, progress, heartbeat, and errors |
| `Conversation` / `Message` | User chat sessions and persisted exchanges |
| `StudyNote` | Generated structured note and optional frame reference |
| `Quiz` | Question, options, correct option, explanation, and source evidence |

The application supports SQLite only, by default at `backend/data/app.db`,
configured with WAL mode and a 30-second busy timeout. `DATABASE_URL` may
select a different SQLite file, but non-SQLite database URLs are rejected.
SQLAlchemy models define the schema; startup code creates tables and applies
additive compatibility migrations. There is no separate migration CLI in the
current repository.

By default, uploaded media and extracted frames are stored under
`backend/data/uploads/` and `backend/data/frames/`, with user/video-specific
subdirectories. Temporary audio and downloaded YouTube assets are cleaned up
after processing. Back up the database and required media files together.

## 8. API Overview

Interactive API documentation is available at `http://127.0.0.1:8000/docs`
when the backend is running.

| Method and path | Purpose |
|---|---|
| `GET /api/health` | Health and runtime information |
| `POST /api/auth/register` | Register and return an access token |
| `POST /api/auth/login` | Authenticate and return an access token |
| `GET /api/auth/me` | Return the current authenticated user |
| `GET /api/videos` | List videos owned by the current user |
| `POST /api/videos/upload` | Upload and queue a local video |
| `POST /api/videos/youtube` | Register and queue a YouTube video |
| `GET /api/videos/{id}` | Return video details and related resources |
| `GET /api/videos/{id}/status` | Return job progress and resource statuses |
| `POST /api/videos/{id}/retry` | Retry failed/incomplete processing |
| `GET /api/videos/{id}/frames` | List extracted frame metadata |
| `GET /api/videos/{id}/frames/{frame_id}/image` | Retrieve an owned frame image |
| `GET /api/videos/{id}/stream` | Stream an owned uploaded video |
| `POST /api/chat` | Ask a video-grounded question |
| `GET /api/search` | Search stored video learning content |
| `GET /api/notes` and `GET /api/videos/{id}/notes` | List notes |
| `POST /api/videos/{id}/notes/generate` | Generate notes |
| `GET /api/videos/{id}/notes/export/pdf` | Export notes as PDF |
| `GET /api/videos/{id}/notes/export/docx` | Export notes as DOCX |
| `GET /api/videos/{id}/quizzes` | List quizzes |
| `POST /api/videos/{id}/quizzes/generate` | Generate quizzes |
| `POST /api/videos/{id}/quizzes/submit` | Evaluate submitted answers |
| `GET /api/conversations` | List chat history |
| `GET /api/conversations/{conversation_id}` | Retrieve a conversation |
| `DELETE /api/conversations/{conversation_id}` | Delete a conversation |

All protected requests use `Authorization: Bearer <JWT>`. Video stream and
frame-image endpoints also accept a `token` query parameter for browser media
elements that cannot attach authorization headers; avoid exposing such URLs in
logs or public links. The frontend routes protected API calls through a shared
authenticated request helper. A 401 clears the invalid session and returns the
browser to sign-in instead of continuing to retry protected requests. Session
logout is also synchronized across browser tabs.

## 9. Configuration

Backend settings are loaded by Pydantic Settings from `backend/.env` and can
also be provided as process environment variables. `.env.example` contains a
starter subset. Common settings include:

| Variable | Default / purpose |
|---|---|
| `DATABASE_URL` | SQLite under `backend/data/`; alternate SQLite file only |
| `GROQ_API_KEY` | Enables Groq language generation |
| `GROQ_MODEL` | Default language model (`openai/gpt-oss-120b`) |
| `GROQ_FAST_MODEL` / `GROQ_ACCURATE_MODEL` | Task-specific model selection |
| `USE_LOCAL_FASTER_WHISPER` | Local speech recognition; defaults to `True` |
| `WHISPER_MODEL_SIZE` | Local model size; defaults to `base` |
| `WHISPER_DEVICE` / `WHISPER_COMPUTE_TYPE` | Defaults to `cpu` / `int8` |
| `FRAME_INTERVAL_SECONDS` | Default frame sampling interval, 10 seconds |
| `FRAME_MAX_WIDTH` | Maximum extracted frame width, 960 pixels |
| `LOCAL_EMBEDDING_MODEL` | Sentence Transformer model identifier |
| `MAX_UPLOAD_SIZE_MB` | Upload limit, 100 MiB |
| `UPLOAD_DIR` / `FRAMES_DIR` | Persistent media locations |
| `SECRET_KEY` | HS256 JWT signing key; stable development-only default, replace for deployment |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime; defaults to 1440 minutes |
| `CORS_ORIGINS` | Allowed browser origins |
| `STUDY_NOTES_TPM_LIMIT` and related settings | Study-note model token budgeting |

The frontend accepts `VITE_API_URL` as a backend origin override. If omitted,
the frontend uses `/api`, which the Vite development server proxies to
`http://127.0.0.1:8000`.

## 10. Local Development Setup

### Prerequisites

- Python 3.10 or later (see the project README for the current supported floor)
- Node.js 18 or later and npm
- FFmpeg and FFprobe available on `PATH` or supplied by the configured FFmpeg
  package
- Tesseract OCR data; the repository may include English data under
  `backend/data/tessdata`
- A Groq API key for language-generation features

### Backend (Windows PowerShell)

From the repository root:

```powershell
python -m venv backend\venv
backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

Edit `backend\.env` and set `GROQ_API_KEY` and a strong `SECRET_KEY`. Start the
backend using the startup-aware development launcher:

```powershell
backend\venv\Scripts\python.exe backend\dev_server.py
```

The API is served at `http://127.0.0.1:8000`; its Swagger UI is at `/docs`.

### Frontend

In another terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The Vite proxy forwards API calls to the local
backend.

### Production build

```powershell
Set-Location frontend
npm run build
```

The generated static assets are placed in `frontend/dist`.

## 11. Testing

Backend tests are primarily Python `unittest` modules under `backend/` and
`backend/tests/`. From the `backend` directory, focused extraction, completion,
and persistence regression tests can be run with:

```powershell
.\venv\Scripts\python.exe -m unittest `
  test_frame_extraction `
  test_video_processing_completion `
  test_video_processor_frames
```

The repository also includes suites for API chat, transcription, OCR, frame
indexing, image paths, workflow, and authentication. The frontend currently
provides a production build command rather than a configured unit-test script.

## 12. Security and Deployment Notes

- Passwords are salted and hashed with PBKDF2-HMAC-SHA256. JWTs use HS256 and
  the configured signing key.
- Protected API handlers resolve the current user and scope video access to
  that owner. Keep file storage paths and database backups private.
- The development `SECRET_KEY` is a fixed local-only fallback so restarting the
  backend does not invalidate development sessions. Production startup rejects
  this fallback; configure a high-entropy secret through the deployment
  environment. Do not commit `.env` or credentials.
- Restrict `CORS_ORIGINS` to the actual frontend origins. The code defaults
  include permissive development configuration; do not rely on that default
  for a public deployment.
- Set `DEBUG=False` in deployment and terminate TLS at a trusted reverse proxy
  or hosting platform.
- Chat, note, quiz, and transcription requests may send user questions,
  transcript excerpts, or audio to configured external AI providers. Review
  provider retention and privacy policies before processing sensitive content.
- The worker queues are in-process, not a durable external task queue. A host
  restart can interrupt active processing; use persistent storage and invoke
  the retry endpoint for failed or incomplete videos.
- Monitor the health endpoint, processing status endpoint, and backend logs.
  Do not treat synthetic fallback transcript text as verified lecture content.

## 13. Troubleshooting

| Symptom | Checks |
|---|---|
| Frontend cannot reach the API | Confirm backend health at `/health`; verify Vite proxy or `VITE_API_URL` |
| Login repeatedly expires | Check browser storage and JWT expiry; verify the backend signing key is stable |
| Transcription is empty or implausible | Check Faster-Whisper model availability, audio extraction, provider keys, and fallback behavior |
| Video is not completed | Inspect `/api/videos/{id}/status`, its resource-specific errors, and backend logs |
| No frames appear | Verify FFmpeg/FFprobe, source-file availability, frame interval, and frame extraction status |
| OCR or visual search is missing | Check Tesseract data, frame paths, and per-frame OCR/description/embedding statuses |
| Groq generation fails | Verify `GROQ_API_KEY`, configured model availability, provider quota, and network access |
| SQLite appears locked | Keep WAL files with the database, avoid deleting a live database, and inspect concurrent writes |
