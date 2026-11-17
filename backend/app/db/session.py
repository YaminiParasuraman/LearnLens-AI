from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# SQLite connection configuration for multi-threaded FastAPI access
connect_args = {
    "check_same_thread": False,
    "timeout": 30.0  # Wait up to 30s instead of failing with 'database is locked' immediately
} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False
)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        # WAL mode allows concurrent readers and writers without database locking
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=30000;")  # 30,000 milliseconds = 30 seconds
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def migrate_db_columns():
    """Ensure newly added columns exist in SQLite database without losing data."""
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
            if "source_url" not in existing_video_cols:
                conn.execute(text("ALTER TABLE videos ADD COLUMN source_url VARCHAR(500)"))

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

            conn.commit()
    except Exception:
        pass


