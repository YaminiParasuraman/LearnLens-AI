"""
Safe SQLite-to-Supabase PostgreSQL Data Migration Utility for LearnLens AI.

Features:
- Read-only access to source SQLite database (never modifies or deletes SQLite data)
- Dry-run mode (--dry-run) and explicit execution mode (--execute)
- Dependency-ordered migration preserving primary keys, foreign keys, and password hashes
- Duplicate/conflict detection (never silently overwrites existing PostgreSQL rows)
- Transactional execution with automatic rollback on error
- PostgreSQL identity sequence reset after explicit ID imports
- Local media file inventory report for separate Supabase Storage migration
"""
import argparse
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import psycopg2
from psycopg2.extras import execute_values

# Dependency-ordered tables matching backend/app/models/models.py
MIGRATION_TABLES: List[Dict[str, Any]] = [
    {
        "name": "users",
        "columns": ["id", "full_name", "email", "hashed_password", "is_active", "preferences", "created_at"],
        "unique_col": "email",
    },
    {
        "name": "videos",
        "columns": [
            "id", "owner_user_id", "title", "filename", "file_path", "file_size",
            "mime_type", "duration", "status", "error_message", "source_url", "created_at",
        ],
    },
    {
        "name": "transcripts",
        "columns": ["id", "video_id", "segment_id", "start_time", "end_time", "text", "source_type", "created_at"],
    },
    {
        "name": "video_frames",
        "columns": [
            "id", "video_id", "frame_index", "timestamp", "timestamp_formatted",
            "filename", "file_path", "ocr_text", "visual_description", "embedding", "created_at",
        ],
    },
    {
        "name": "conversations",
        "columns": ["id", "video_id", "user_id", "title", "created_at"],
    },
    {
        "name": "messages",
        "columns": ["id", "conversation_id", "sender", "text", "evidence_timestamp", "evidence_text", "created_at"],
    },
    {
        "name": "study_notes",
        "columns": [
            "id", "video_id", "title", "description", "timestamp", "section_key",
            "code_snippet", "code_explanation", "frame_id", "frame_image_url", "items_json", "created_at",
        ],
    },
    {
        "name": "quizzes",
        "columns": [
            "id", "video_id", "question", "options", "correct_answer", "explanation",
            "source_transcript", "timestamp", "question_type", "created_at",
        ],
    },
    {
        "name": "transcript_chunks",
        "columns": [
            "id", "video_id", "chunk_index", "start_time", "end_time",
            "timestamp_formatted", "text", "embedding", "created_at",
        ],
    },
    {
        "name": "processing_jobs",
        "columns": [
            "id", "video_id", "user_id", "status", "current_stage", "started_at",
            "ended_at", "elapsed_seconds", "last_heartbeat_at", "error_message", "created_at",
        ],
    },
]


def normalize_pg_url(url: str) -> str:
    """Ensure PostgreSQL URL is compatible with psycopg2."""
    url = url.strip()
    if url.startswith("postgresql+psycopg2://"):
        return url.replace("postgresql+psycopg2://", "postgresql://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


def connect_sqlite_readonly(sqlite_path: Path) -> sqlite3.Connection:
    """Open SQLite database in strict read-only mode."""
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {sqlite_path}")
    uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_pg_count(pg_cur, table: str) -> int:
    pg_cur.execute(f"SELECT COUNT(1) FROM {table};")
    return pg_cur.fetchone()[0]


def get_existing_ids(pg_cur, table: str) -> set:
    pg_cur.execute(f"SELECT id FROM {table};")
    return {row[0] for row in pg_cur.fetchall()}


def get_existing_emails(pg_cur) -> set:
    pg_cur.execute("SELECT LOWER(email) FROM users;")
    return {row[0] for row in pg_cur.fetchall()}


def report_local_media(backend_dir: Path) -> None:
    """Report local video and frame files that must be uploaded to Supabase Storage separately."""
    uploads_dir = backend_dir / "data" / "uploads"
    frames_dir = backend_dir / "data" / "frames"
    upload_count = len(list(uploads_dir.glob("*"))) if uploads_dir.exists() else 0
    frame_count = len(list(frames_dir.glob("*"))) if frames_dir.exists() else 0
    print("\n--- Local Media Storage Report (Not Migrated to PostgreSQL) ---")
    print(f"  Uploaded videos ({uploads_dir}): {upload_count} files -> Upload to Supabase Storage 'videos' bucket")
    print(f"  Extracted frames ({frames_dir}): {frame_count} files -> Upload to Supabase Storage 'frames' bucket")


def run_migration(sqlite_path: Path, pg_url: str, dry_run: bool, auto_yes: bool) -> int:
    backend_dir = Path(__file__).resolve().parent.parent
    print(f"Source SQLite: {sqlite_path}")
    print(f"Mode: {'DRY-RUN (no changes will be written)' if dry_run else 'EXECUTE (writing to PostgreSQL)'}")

    sq_conn = connect_sqlite_readonly(sqlite_path)
    pg_conn = psycopg2.connect(normalize_pg_url(pg_url))
    pg_conn.autocommit = False

    summary: List[Tuple[str, int, int, int, int]] = []  # table, src_count, pg_before, to_insert, conflicts

    try:
        with pg_conn.cursor() as pg_cur:
            # Verify destination tables exist
            pg_cur.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';"
            )
            pg_tables = {r[0] for r in pg_cur.fetchall()}
            missing = [t["name"] for t in MIGRATION_TABLES if t["name"] not in pg_tables]
            if missing:
                print(f"\n[ERROR] Missing tables in Supabase PostgreSQL: {missing}")
                print("Run supabase_migration.sql in Supabase SQL Editor first.")
                return 1

            if not dry_run and not auto_yes:
                confirm = input("\nProceed with migrating records into Supabase PostgreSQL? (yes/no): ").strip().lower()
                if confirm != "yes":
                    print("Migration cancelled by user.")
                    return 0

            for table_cfg in MIGRATION_TABLES:
                tname = table_cfg["name"]
                cols = table_cfg["columns"]
                col_list = ", ".join(cols)

                rows = sq_conn.execute(f"SELECT {col_list} FROM {tname} ORDER BY id ASC;").fetchall()
                src_count = len(rows)
                pg_before = get_pg_count(pg_cur, tname)
                existing_ids = get_existing_ids(pg_cur, tname)
                existing_emails = get_existing_emails(pg_cur) if tname == "users" else set()

                insert_rows = []
                conflicts = 0
                for r in rows:
                    row_dict = dict(zip(cols, r))
                    if row_dict["id"] in existing_ids:
                        conflicts += 1
                        continue
                    if tname == "users" and row_dict["email"].lower() in existing_emails:
                        conflicts += 1
                        continue
                    insert_rows.append(tuple(row_dict[c] for c in cols))

                if not dry_run and insert_rows:
                    insert_sql = f"INSERT INTO {tname} ({col_list}) VALUES %s;"
                    execute_values(pg_cur, insert_sql, insert_rows, page_size=500)

                summary.append((tname, src_count, pg_before, len(insert_rows), conflicts))

            if not dry_run:
                # Reset PostgreSQL identity sequences
                for table_cfg in MIGRATION_TABLES:
                    tname = table_cfg["name"]
                    pg_cur.execute(
                        f"SELECT setval(pg_get_serial_sequence('{tname}', 'id'), COALESCE((SELECT MAX(id) FROM {tname}), 1));"
                    )
                pg_conn.commit()
                print("\n[SUCCESS] Migration committed and PostgreSQL sequences reset.")
            else:
                pg_conn.rollback()
                print("\n[DRY-RUN COMPLETE] No changes were written to PostgreSQL.")

    except Exception as exc:
        pg_conn.rollback()
        print(f"\n[ERROR] Migration failed and rolled back: {exc}")
        return 1
    finally:
        sq_conn.close()
        pg_conn.close()

    # Print summary table
    print("\n--- Migration Summary ---")
    print(f"{'Table':<20} {'SQLite':>8} {'PG Before':>10} {'Migrated':>10} {'Skipped/Conflict':>18}")
    print("-" * 70)
    for tname, src, pg_b, ins, conf in summary:
        print(f"{tname:<20} {src:>8} {pg_b:>10} {ins:>10} {conf:>18}")

    report_local_media(backend_dir)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate LearnLens AI SQLite data to Supabase PostgreSQL.")
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "app.db",
        help="Path to source SQLite database (default: backend/data/app.db)",
    )
    parser.add_argument(
        "--postgres-url",
        type=str,
        default="",
        help="Supabase PostgreSQL connection URL (defaults to DATABASE_URL env var or backend/.env)",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--dry-run", action="store_true", default=True, help="Preview migration without writing (default)")
    mode_group.add_argument("--execute", action="store_true", help="Execute migration and write to PostgreSQL")
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation prompt")

    args = parser.parse_args()
    pg_url = args.postgres_url or os.getenv("DATABASE_URL", "")
    if not pg_url or pg_url.startswith("sqlite"):
        try:
            backend_dir = Path(__file__).resolve().parent.parent
            if str(backend_dir) not in sys.path:
                sys.path.insert(0, str(backend_dir))
            from app.core.config import settings
            pg_url = settings.sqlalchemy_database_url
        except Exception:
            pass

    if not pg_url or pg_url.startswith("sqlite"):
        print("[ERROR] Please provide a valid PostgreSQL URL via --postgres-url, DATABASE_URL env var, or backend/.env.")
        sys.exit(1)

    dry_run = not args.execute
    sys.exit(run_migration(args.sqlite_path, pg_url, dry_run=dry_run, auto_yes=args.yes))


if __name__ == "__main__":
    main()
