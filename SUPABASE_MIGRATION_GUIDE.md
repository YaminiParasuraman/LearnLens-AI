# LearnLens AI – Supabase Migration & Deployment Guide

## 1. Architecture
- **Frontend**: React + Vite (Netlify)
- **Backend**: FastAPI + Python (Render)
- **Database**: Supabase PostgreSQL (`DATABASE_URL`)
- **Object Storage**: Supabase Storage (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`)

## 2. Supabase Setup
1. Create a project at [supabase.com](https://supabase.com).
2. **PostgreSQL**: Go to **Project Settings → Database → Connection string (URI)** and copy the PostgreSQL URI (append `?sslmode=require` if not present).
3. **Storage**: Go to **Storage → New bucket**, create a **private** bucket named `learnlens-ai`.
4. **API Keys**: Go to **Project Settings → API** and copy `Project URL` (`SUPABASE_URL`) and `service_role` key (`SUPABASE_SERVICE_ROLE_KEY`, backend-only).

## 3. Environment Variables (`backend/.env`)
```powershell
DATABASE_URL="postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require"
SUPABASE_URL="https://<project-ref>.supabase.co"
SUPABASE_SERVICE_ROLE_KEY="<your-service-role-key>"
SUPABASE_STORAGE_BUCKET="learnlens-ai"
```

## 4. Install Dependencies & Run Migrations (PowerShell)
```powershell
cd backend
.\venv\Scripts\pip install -r requirements.txt

# 1. Migrate SQLite (app.db) -> Supabase PostgreSQL (non-destructive)
.\venv\Scripts\python.exe scripts\migrate_sqlite_to_supabase.py --sqlite-path .\data\app.db

# 2. Migrate local uploads/ & frames/ -> Supabase Storage (non-destructive)
.\venv\Scripts\python.exe scripts\migrate_local_to_supabase.py
```

## 5. Backup & Rollback
- Your original `backend/data/app.db` and local `backend/data/uploads/` + `backend/data/frames/` are **never deleted** by the migration scripts.
- To roll back locally, point `DATABASE_URL` back to `sqlite:///./data/app.db`.
