# PHASE 4 – SQLite-Only Database and Persistent File Storage Report

**Date:** 2026-12-21  
**Status:** COMPLETE

## Summary of Changes

1. **PostgreSQL Removal & SQLite-Only Enforcement**:
   - `backend/app/core/config.py`: Removed `postgres://` / `postgresql://` URL normalization. `sqlalchemy_database_url` now enforces `sqlite` URLs, resolves relative `sqlite:///./...` paths against `BASE_DIR`, and ensures the database directory exists.
   - `backend/app/db/session.py`: Removed all PostgreSQL connection pooling and `if not is_sqlite:` branches. Configured SQLite with `PRAGMA foreign_keys=ON;`, `PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, and `PRAGMA busy_timeout=30000;`.
   - `backend/requirements.txt`: Removed `psycopg[binary]` and `psycopg2-binary`.
   - `backend/.env.example`: Removed PostgreSQL/Supabase URL examples and documented SQLite-only `DATABASE_URL="sqlite:///./data/app.db"` plus `UPLOAD_DIR`, `FRAMES_DIR`, `MAX_UPLOAD_SIZE_MB`, and `ALLOWED_EXTENSIONS`.

2. **Persistent Local File Storage Abstraction**:
   - Created `backend/app/services/storage_service.py` (`LocalStorageService`) with user-scoped upload/frame directories, path-traversal-safe `resolve_safe_path()`, safe `cleanup_file()`, and WAL-safe `backup_sqlite_db()` using `sqlite3.Connection.backup()`.

3. **Backup & Restore Procedure**:
   - **Backup:** Use `LocalStorageService.backup_sqlite_db(Path("backend/data/app.db"), Path("backups/app.db"))` (handles WAL mode safely without stopping reads) and archive `backend/data/uploads/` and `backend/data/frames/`.
   - **Restore:** Stop the backend, replace `backend/data/app.db` (removing any stale `-wal`/`-shm` files) and restore `uploads/` and `frames/`, then restart.

4. **Tests Added & Executed**:
   - Added `backend/tests/test_sqlite_and_storage.py` (4 tests covering SQLite-only config rejection of Postgres, `PRAGMA foreign_keys=ON` & `WAL` mode, idempotent `migrate_db_columns()`, path traversal rejection, and WAL-safe backup).
