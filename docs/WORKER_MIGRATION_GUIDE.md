# LearnLens AI – SQLite to Supabase PostgreSQL Migration Guide

## 1. Back Up Your SQLite Database
Before doing anything, create an online-safe backup of `backend/data/app.db` (which uses WAL mode):
```powershell
backend\venv\Scripts\python.exe -c "import sqlite3; src=sqlite3.connect('backend/data/app.db'); dst=sqlite3.connect('backend/data/app_backup.db'); src.backup(dst); dst.close(); src.close()"
```

## 2. Configure the PostgreSQL Connection String
Get your Supabase PostgreSQL connection string from **Supabase Dashboard → Project Settings → Database** (use the Transaction/Session pooler or Direct connection with `?sslmode=require`).
Set it in your shell (never commit it to Git or put it in React frontend code):
```powershell
$env:DATABASE_URL="postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require"
```

## 3. Install Dependencies
```powershell
backend\venv\Scripts\pip.exe install -r backend/requirements.txt
```

## 4. Run in Dry-Run Mode
Preview the migration without writing any rows to PostgreSQL:
```powershell
backend\venv\Scripts\python.exe backend/scripts/migrate_sqlite_to_supabase.py --dry-run
```

## 5. Interpret Dry-Run Results
- **SQLite**: Total rows in your local `app.db`.
- **PG Before**: Existing rows in Supabase PostgreSQL.
- **Migrated**: Rows that will be inserted.
- **Skipped/Conflict**: Rows whose `id` (or `email` for `users`) already exists in PostgreSQL. These are skipped to prevent overwriting data.

## 6. Execute the Real Migration
Once the dry-run looks good:
```powershell
backend\venv\Scripts\python.exe backend/scripts/migrate_sqlite_to_supabase.py --execute
```
Type `yes` when prompted to confirm.

## 7. Verify Migrated Records
In Supabase SQL Editor, run:
```sql
SELECT 'users' AS tbl, COUNT(*) FROM users
UNION ALL SELECT 'videos', COUNT(*) FROM videos
UNION ALL SELECT 'transcripts', COUNT(*) FROM transcripts
UNION ALL SELECT 'transcript_chunks', COUNT(*) FROM transcript_chunks
UNION ALL SELECT 'video_frames', COUNT(*) FROM video_frames
UNION ALL SELECT 'conversations', COUNT(*) FROM conversations
UNION ALL SELECT 'messages', COUNT(*) FROM messages
UNION ALL SELECT 'study_notes', COUNT(*) FROM study_notes
UNION ALL SELECT 'quizzes', COUNT(*) FROM quizzes
UNION ALL SELECT 'processing_jobs', COUNT(*) FROM processing_jobs;
```

## 8. Identity Sequences
`migrate_sqlite_to_supabase.py` automatically resets all PostgreSQL identity sequences (`setval(pg_get_serial_sequence(...))`) after importing explicit IDs so new inserts receive `MAX(id) + 1`.

## 9. Handling Migration Errors
The script wraps the migration in a single transaction. If any error occurs, it rolls back cleanly, leaving PostgreSQL unchanged. Fix the reported issue and re-run `--dry-run` first.

## 10. Avoiding Duplicate Migrations
The script checks existing `id`s (and `users.email`) before inserting and skips any existing records. It will never truncate or overwrite existing rows.

## 11. Verify Login Still Works
Existing `PBKDF2-HMAC-SHA256` password hashes are copied verbatim. Point `DATABASE_URL` in `backend/.env` to Supabase PostgreSQL, start FastAPI, and log in with an existing user's email and password.

## 12. Verify User Data Isolation
Log in as two different users and confirm each user only sees their own `videos` (`owner_user_id`) and `conversations` (`user_id`).

## 13. Migrate Video & Frame Files to Supabase Storage
PostgreSQL only stores file paths, not binary media:
1. Create two buckets in Supabase Storage: `videos` and `frames`.
2. Upload files from `backend/data/uploads/` to `videos` and `backend/data/frames/` to `frames`.
3. Update `videos.file_path` and `video_frames.file_path` if your bucket object paths differ from the local paths.
