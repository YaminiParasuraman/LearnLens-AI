# Database

## Local Development (SQLite)
- Default local database file: `database/app.db` (gitignored).
- Configured via `DATABASE_URL="sqlite:///../database/app.db"` in `backend/.env`.

## Production (Supabase PostgreSQL)
- Configured via `DATABASE_URL` in `backend/.env` / deployment environment variables.

## Directory Structure
- `migrations/`: Data and schema migration scripts (`migrate_local_to_supabase.py`, `migrate_media_to_supabase_storage.py`, `migrate_sqlite_to_supabase.py`).
- `seeds/`: Seed data scripts (application-level seeding also lives in `backend/app/db/seed.py`).
