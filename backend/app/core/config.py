from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
from pathlib import Path

# Base directory for the backend (points to /backend)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    BASE_DIR: Path = BASE_DIR
    APP_NAME: str = "Video RAG Learning Assistant Backend"
    DEBUG: bool = True
    PORT: int = 8000
    HOST: str = "127.0.0.1"
    
    # CORS (Allows React + Vite frontend access)
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*"
    ]
    
    # SQLite Database (always resolves correctly regardless of current working directory)
    DATABASE_URL: str = f"sqlite:///{DATA_DIR.as_posix()}/app.db"
    
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    # Groq Task-Based Model Selection
    GROQ_FAST_MODEL: str = "openai/gpt-oss-20b"
    GROQ_ACCURATE_MODEL: str = "openai/gpt-oss-120b"
    STUDY_NOTES_TPM_LIMIT: int = 8000
    STUDY_NOTES_TPM_SAFETY_MARGIN: int = 1200
    STUDY_NOTES_MAX_INPUT_TOKENS: int = 5600
    STUDY_NOTES_OUTPUT_TOKEN_RESERVE: int = 1200

    # Local Faster-Whisper STT (CPU INT8 for 8 GB RAM)
    USE_LOCAL_FASTER_WHISPER: bool = True
    WHISPER_MODEL_SIZE: str = "base"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"
    WHISPER_CPU_THREADS: int = 4

    # Frame Extraction
    FRAME_INTERVAL_SECONDS: int = 10
    FRAME_MAX_WIDTH: int = 960

    # Embedding & RAG Indexing
    EMBEDDING_BATCH_SIZE: int = 32
    LOCAL_EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    LOCAL_EMBEDDING_VERSION: str = "1"
    
    # JWT Authentication
    SECRET_KEY: str = "learnlens-ai-secret-key-change-this-in-production-2024"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    
    # Upload limits & directories
    MAX_UPLOAD_SIZE_MB: int = 100
    UPLOAD_DIR: str = str(DATA_DIR / "uploads")
    FRAMES_DIR: str = str(DATA_DIR / "frames")
    
    # Allowed file extensions for video upload
    ALLOWED_EXTENSIONS: List[str] = [".mp4", ".mov", ".webm", ".m4v"]

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore"
    )

    @property
    def sqlalchemy_database_url(self) -> str:
        """Normalize DATABASE_URL for SQLAlchemy (supports SQLite and Render/Supabase PostgreSQL)."""
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg2://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def frames_path(self) -> Path:
        path = Path(self.FRAMES_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
