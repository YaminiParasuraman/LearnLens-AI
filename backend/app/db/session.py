from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

db_url = settings.sqlalchemy_database_url
IS_SQLITE = db_url.startswith("sqlite")

if IS_SQLITE:
    engine = create_engine(
        db_url,
        connect_args={
            "check_same_thread": False,
            "timeout": 30.0,
        },
        echo=False,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=30000;")
        cursor.close()
else:
    pg_connect_args = {}
    if "sslmode=" not in db_url:
        pg_connect_args["sslmode"] = "require"
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_recycle=300,
        connect_args=pg_connect_args,
        echo=False,
    )


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _add_missing_columns(conn):
    """Add any model column that an older PostgreSQL table does not have yet."""
    from sqlalchemy import inspect, text
    from app.db.base import Base

    inspector = inspect(conn)
    quote = conn.dialect.identifier_preparer.quote
    for table in Base.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            sql = (
                f"ALTER TABLE {quote(table.name)} ADD COLUMN IF NOT EXISTS "
                f"{quote(column.name)} {column.type.compile(conn.dialect)}"
            )
            default = getattr(column.default, "arg", None)
            if isinstance(default, (int, str)):
                value = str(default).replace("'", "''")
                sql += f" DEFAULT '{value}'"
                if not column.nullable:
                    sql += " NOT NULL"
            conn.execute(text(sql))


def migrate_db_columns():
    """Ensure newly added columns exist in PostgreSQL or SQLite without losing data."""
    if not IS_SQLITE:
        from sqlalchemy import text
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE processing_jobs "
                "ADD COLUMN IF NOT EXISTS progress_percent INTEGER NOT NULL DEFAULT 0"
            ))
            conn.execute(text(
                "ALTER TABLE processing_jobs "
                "ADD COLUMN IF NOT EXISTS worker_id VARCHAR(120)"
            ))
            conn.execute(text(
                "ALTER TABLE processing_jobs "
                "ADD COLUMN IF NOT EXISTS lease_expires_at TIMESTAMP"
            ))
            video_columns = {
                row[0]
                for row in conn.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'videos' AND table_schema = current_schema()"
                )).fetchall()
            }
            added_task_statuses = (
                "transcript_status" not in video_columns
                or "frames_status" not in video_columns
            )
            conn.execute(text(
                "ALTER TABLE videos ADD COLUMN IF NOT EXISTS "
                "transcript_status VARCHAR(20) NOT NULL DEFAULT 'pending'"
            ))
            conn.execute(text(
                "ALTER TABLE videos ADD COLUMN IF NOT EXISTS transcript_error TEXT"
            ))
            conn.execute(text(
                "ALTER TABLE videos ADD COLUMN IF NOT EXISTS "
                "frames_status VARCHAR(20) NOT NULL DEFAULT 'pending'"
            ))
            conn.execute(text(
                "ALTER TABLE videos ADD COLUMN IF NOT EXISTS frames_error TEXT"
            ))
            for name, definition in (
                ("ocr_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("ocr_error", "TEXT"),
                ("description_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("description_error", "TEXT"),
                ("embedding_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("embedding_error", "TEXT"),
            ):
                conn.execute(text(
                    f"ALTER TABLE videos ADD COLUMN IF NOT EXISTS {name} {definition}"
                ))
            conn.execute(text(
                "ALTER TABLE videos ADD COLUMN IF NOT EXISTS "
                "frame_interval INTEGER NOT NULL DEFAULT 10"
            ))
            for table, status_columns in (
                ("video_frames", (
                    ("ocr_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                    ("ocr_error", "TEXT"),
                    ("description_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                    ("description_error", "TEXT"),
                    ("embedding_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                    ("embedding_error", "TEXT"),
                )),
                ("transcript_chunks", (
                    ("embedding_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                    ("embedding_error", "TEXT"),
                )),
            ):
                for name, definition in status_columns:
                    conn.execute(text(
                        f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {definition}"
                    ))
            if added_task_statuses:
                conn.execute(text("""
                    UPDATE videos
                    SET transcript_status = CASE
                        WHEN EXISTS (
                            SELECT 1 FROM transcripts WHERE transcripts.video_id = videos.id
                        ) THEN 'ready'
                        WHEN status = 'Failed' THEN 'failed'
                        ELSE 'pending'
                    END,
                    frames_status = CASE
                        WHEN EXISTS (
                            SELECT 1 FROM video_frames WHERE video_frames.video_id = videos.id
                        ) THEN 'ready'
                        WHEN status = 'Failed' THEN 'failed'
                        ELSE 'pending'
                    END
                """))
            _add_missing_columns(conn)
        return
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            # 1. Migrate study_notes table
            result = conn.execute(text("PRAGMA table_info(study_notes)")).fetchall()
            existing_notes_cols = {row[1] for row in result}
            
            new_note_columns = [
                ("section_key", "VARCHAR(100)"),
                ("code_snippet", "TEXT"),
                ("code_explanation", "TEXT"),
                ("frame_id", "INTEGER"),
                ("frame_image_url", "VARCHAR(500)"),
                ("items_json", "TEXT"),
            ]
            for col_name, col_type in new_note_columns:
                if col_name not in existing_notes_cols:
                    conn.execute(text(f"ALTER TABLE study_notes ADD COLUMN {col_name} {col_type}"))

            # 2. Migrate quizzes table
            quiz_result = conn.execute(text("PRAGMA table_info(quizzes)")).fetchall()
            existing_quiz_cols = {row[1] for row in quiz_result}
            
            new_quiz_columns = [
                ("source_transcript", "TEXT"),
                ("timestamp", "VARCHAR(50)"),
                ("question_type", "VARCHAR(50)"),
            ]
            for col_name, col_type in new_quiz_columns:
                if col_name not in existing_quiz_cols:
                    conn.execute(text(f"ALTER TABLE quizzes ADD COLUMN {col_name} {col_type}"))

            # 3. Migrate videos table
            video_result = conn.execute(text("PRAGMA table_info(videos)")).fetchall()
            existing_video_cols = {row[1] for row in video_result}
            added_task_statuses = (
                "transcript_status" not in existing_video_cols
                or "frames_status" not in existing_video_cols
            )
            if "source_url" not in existing_video_cols:
                conn.execute(text("ALTER TABLE videos ADD COLUMN source_url VARCHAR(500)"))
            video_task_columns = [
                ("transcript_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("transcript_error", "TEXT"),
                ("frames_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("frames_error", "TEXT"),
                ("ocr_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("ocr_error", "TEXT"),
                ("description_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("description_error", "TEXT"),
                ("embedding_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("embedding_error", "TEXT"),
                ("frame_interval", "INTEGER NOT NULL DEFAULT 10"),
            ]
            for col_name, col_type in video_task_columns:
                if col_name not in existing_video_cols:
                    conn.execute(
                        text(f"ALTER TABLE videos ADD COLUMN {col_name} {col_type}")
                    )
            if added_task_statuses:
                conn.execute(text("""
                    UPDATE videos
                    SET transcript_status = CASE
                        WHEN EXISTS (
                            SELECT 1 FROM transcripts WHERE transcripts.video_id = videos.id
                        ) THEN 'ready'
                        WHEN status = 'Failed' THEN 'failed'
                        ELSE 'pending'
                    END,
                    frames_status = CASE
                        WHEN EXISTS (
                            SELECT 1 FROM video_frames WHERE video_frames.video_id = videos.id
                        ) THEN 'ready'
                        WHEN status = 'Failed' THEN 'failed'
                        ELSE 'pending'
                    END
                """))
            if "owner_user_id" not in existing_video_cols:
                conn.execute(text("ALTER TABLE videos ADD COLUMN owner_user_id INTEGER REFERENCES users(id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_videos_owner_user_id ON videos (owner_user_id)"))
                # Retroactively assign existing videos with NULL owner_user_id to the first user (User ID 1)
                # so existing uploaded data is preserved and not orphaned
                conn.execute(text("UPDATE videos SET owner_user_id = 1 WHERE owner_user_id IS NULL"))

            # 4. Migrate transcripts table
            transcript_result = conn.execute(text("PRAGMA table_info(transcripts)")).fetchall()
            existing_transcript_cols = {row[1] for row in transcript_result}
            if "source_type" not in existing_transcript_cols:
                conn.execute(text("ALTER TABLE transcripts ADD COLUMN source_type VARCHAR(50) DEFAULT 'upload'"))

            # 5. Migrate users table (add preferences JSON column if missing)
            user_result = conn.execute(text("PRAGMA table_info(users)")).fetchall()
            existing_user_cols = {row[1] for row in user_result}
            if "preferences" not in existing_user_cols and "id" in existing_user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN preferences TEXT"))
            if "display_name" not in existing_user_cols and "id" in existing_user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN display_name VARCHAR(255)"))
            if "avatar_data" not in existing_user_cols and "id" in existing_user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN avatar_data TEXT"))

            # 6. Migrate frame and embedding resource statuses
            frames_result = conn.execute(text("PRAGMA table_info(video_frames)")).fetchall()
            existing_frames_cols = {row[1] for row in frames_result}
            if "ocr_text" not in existing_frames_cols:
                conn.execute(text("ALTER TABLE video_frames ADD COLUMN ocr_text TEXT"))
            for col_name, col_type in (
                ("ocr_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("ocr_error", "TEXT"),
                ("description_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("description_error", "TEXT"),
                ("embedding_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("embedding_error", "TEXT"),
            ):
                if col_name not in existing_frames_cols:
                    conn.execute(
                        text(f"ALTER TABLE video_frames ADD COLUMN {col_name} {col_type}")
                    )

            chunk_result = conn.execute(text("PRAGMA table_info(transcript_chunks)")).fetchall()
            existing_chunk_cols = {row[1] for row in chunk_result}
            for col_name, col_type in (
                ("embedding_status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
                ("embedding_error", "TEXT"),
            ):
                if col_name not in existing_chunk_cols:
                    conn.execute(
                        text(f"ALTER TABLE transcript_chunks ADD COLUMN {col_name} {col_type}")
                    )

            for col_name, expression in (
                ("ocr_status", "CASE WHEN ocr_text IS NOT NULL AND trim(ocr_text) != '' THEN 'ready' ELSE 'pending' END"),
                ("description_status", "'pending'"),
            ):
                if col_name not in existing_frames_cols:
                    conn.execute(text(
                        f"UPDATE video_frames SET {col_name} = {expression}"
                    ))

            if "ocr_status" not in existing_video_cols:
                conn.execute(text("""
                    UPDATE videos SET ocr_status = CASE
                        WHEN EXISTS (
                            SELECT 1 FROM video_frames
                            WHERE video_frames.video_id = videos.id
                              AND video_frames.ocr_text IS NOT NULL
                              AND trim(video_frames.ocr_text) != ''
                        ) THEN 'ready' ELSE 'pending' END
                """))
            if "description_status" not in existing_video_cols:
                conn.execute(text("UPDATE videos SET description_status = 'pending'"))

            # 7. Migrate conversations table (add user_id column if missing)
            conv_result = conn.execute(text("PRAGMA table_info(conversations)")).fetchall()
            existing_conv_cols = {row[1] for row in conv_result}
            if "user_id" not in existing_conv_cols:
                conn.execute(text("ALTER TABLE conversations ADD COLUMN user_id INTEGER REFERENCES users(id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_conversations_user_id ON conversations (user_id)"))
                # Backfill existing conversations with the owner_user_id of their parent video
                conn.execute(text("""
                    UPDATE conversations 
                    SET user_id = (SELECT owner_user_id FROM videos WHERE videos.id = conversations.video_id)
                    WHERE user_id IS NULL AND video_id IS NOT NULL
                """))
                # If any still NULL, set to 1
                conn.execute(text("UPDATE conversations SET user_id = 1 WHERE user_id IS NULL"))

            # 8. Migrate processing_jobs table
            job_result = conn.execute(text("PRAGMA table_info(processing_jobs)")).fetchall()
            existing_job_cols = {row[1] for row in job_result}
            if "progress_percent" not in existing_job_cols:
                conn.execute(text(
                    "ALTER TABLE processing_jobs "
                    "ADD COLUMN progress_percent INTEGER NOT NULL DEFAULT 0"
                ))
            if "retry_count" not in existing_job_cols:
                conn.execute(text(
                    "ALTER TABLE processing_jobs "
                    "ADD COLUMN retry_count INTEGER NOT NULL DEFAULT 0"
                ))
            if "max_retries" not in existing_job_cols:
                conn.execute(text(
                    "ALTER TABLE processing_jobs "
                    "ADD COLUMN max_retries INTEGER NOT NULL DEFAULT 3"
                ))

            conn.commit()
    except Exception:
        raise


