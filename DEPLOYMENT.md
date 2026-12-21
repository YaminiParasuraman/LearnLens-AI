# LearnLens AI – Production Deployment Guide

## 1. Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Node.js 18+** & `npm`
- **FFmpeg** (available on `PATH`):
  - Windows: `winget install Gyan.FFmpeg` (or add `ffmpeg/bin` to `PATH`)
  - Ubuntu/Debian: `sudo apt-get install -y ffmpeg`
- **Tesseract OCR** with English trained data (`eng`):
  - Windows: `winget install UB-Mannheim.TesseractOCR` and add `C:\Program Files\Tesseract-OCR` to `PATH`
  - Ubuntu/Debian: `sudo apt-get install -y tesseract-ocr tesseract-ocr-eng`
- **Groq API Key**: Set `GROQ_API_KEY` in `backend/.env` (never commit `.env`).
- **Playwright (for E2E testing)**: `cd frontend && npx playwright install chromium`
- **RAM**: Minimum 8 GB recommended for Faster-Whisper + Sentence Transformers

## 2. Environment Configuration
1. Copy `backend/.env.example` to `backend/.env` (never commit `.env` to version control).
2. Set mandatory production values:
   ```env
   ENVIRONMENT="production"
   DEBUG=False
   HOST="0.0.0.0"
   PORT=8000
   SECRET_KEY="<generate-with: python -c 'import secrets; print(secrets.token_urlsafe(48))'>"
   CORS_ORIGINS=["https://your-frontend-domain.com"]
   DATABASE_URL="sqlite:///./data/app.db"
   GROQ_API_KEY="<your-groq-api-key>"
   UPLOAD_DIR="./data/uploads"
   FRAMES_DIR="./data/frames"
   ```

## 3. Backend Setup & Startup
```bash
cd backend
python -m venv venv
# Windows: .\venv\Scripts\activate
# Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
```

Run in production (single worker recommended for in-process `ThreadPoolExecutor` video processing & 8 GB RAM target, no `--reload`):
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

- **Health Check**: `GET /health`
- **Database Migrations**: Applied automatically on startup via `Base.metadata.create_all(bind=engine)` and `migrate_db_columns()` (idempotent).
- **Job Recovery**: `video_processor.recover_interrupted_jobs()` runs on startup to re-queue interrupted `Processing` / `Uploaded` jobs.

## 4. Frontend Build & Deployment
```bash
cd frontend
npm install
npm run build
```
Serve `frontend/dist/` behind HTTPS (e.g., Nginx, Caddy, or Cloudflare) with SPA fallback to `index.html` and reverse-proxy `/api` and `/health` to the FastAPI backend.

## 5. Backup & Restore (SQLite + Local Storage)
- **Database**: `backend/data/app.db` (WAL mode + `PRAGMA foreign_keys=ON`). Back up using SQLite online backup (`sqlite3 app.db ".backup 'backup.db'"`) or `LocalStorageService` backup utilities.
- **Media**: Persist `backend/data/uploads/` and `backend/data/frames/` on a durable volume so restarts do not delete uploaded videos or extracted frames.

## 6. Troubleshooting
- **Startup fails with `SECRET_KEY` error**: Ensure `ENVIRONMENT="production"` has a strong, non-default `SECRET_KEY` set in `backend/.env`.
- **CORS errors**: Ensure `CORS_ORIGINS` includes the exact `https://` origin of the frontend (wildcards `*` are rejected in production).
- **Offline token counting**: `tiktoken` falls back deterministically if `o200k_base` is not cached locally.
