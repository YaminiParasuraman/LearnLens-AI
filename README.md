# LearnLens AI — Video RAG Learning Assistant

A full-stack AI-powered video learning assistant that processes lecture videos and YouTube links to generate transcripts, OCR frame extractions, RAG-powered Q&A, study notes, and quizzes.

## Tech Stack
- **Frontend**: React 18, Vite 6, Tailwind CSS 3, Playwright (E2E)
- **Backend**: FastAPI, SQLAlchemy, Pydantic, FastEmbed, Tesseract OCR (`tesserocr`), FFmpeg, `yt-dlp`, Groq API
- **Database & Storage**: SQLite (local dev) / Supabase PostgreSQL & Supabase Storage (production)

## Project Structure
```text
├── frontend/       # React + Vite SPA (src/, public/, e2e/)
├── backend/        # FastAPI application (app/api/v1/endpoints/, core/, models/, schemas/, services/, repositories/, integrations/, middleware/, utils/)
├── database/       # Local SQLite DB (app.db), migrations/, seeds/, README.md
├── data/           # raw/, processed/, external/, exports/, samples/, tessdata/
├── storage/        # uploads/, generated/frames/, cache/, temp/
├── scripts/        # Windows dev startup scripts (run-backend.bat, run-frontend.bat)
├── tests/          # Consolidated backend pytest suite & fixtures/
├── docs/           # Migration & worker guides
└── deployment/     # Dockerfile & .dockerignore
```

## Quick Start

### 1. Environment Setup
- Copy `backend/.env.example` to `backend/.env` and configure `SECRET_KEY`, `GROQ_API_KEY`, `DATABASE_URL`, and `UPLOAD_DIR`/`FRAMES_DIR`.
- Copy `frontend/.env.example` to `frontend/.env` if overriding `VITE_API_URL`.

### 2. Run Backend
```bat
scripts\run-backend.bat
```
Or manually from `backend/`:
```powershell
.\venv\Scripts\python.exe dev_server.py
```

### 3. Run Frontend
```bat
scripts\run-frontend.bat
```
Or manually from `frontend/`:
```powershell
npm run dev
```

## Testing & Build
- **Backend tests** (from `backend/`):
  ```powershell
  $env:PYTHONPATH="."; .\venv\Scripts\python.exe -m pytest ..\tests\backend -q
  ```
- **Frontend build** (from `frontend/`):
  ```powershell
  npm run build
  ```
