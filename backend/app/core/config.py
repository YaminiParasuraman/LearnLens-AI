from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
from pathlib import Path

# Base directory for the backend (points to /backend)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_INSECURE_SECRETS = {
    "",
    "secret",
    "changeme",
    "change-me",
    "learnlens-ai-secret-key-change-this-in-production-2024",
    "learnlens-development-only-secret-key-not-for-production",
}


class Settings(BaseSettings):
    BASE_DIR: Path = BASE_DIR
    APP_NAME: str = "Video RAG Learning Assistant Backend"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    PORT: int = 8000
    HOST: str = "127.0.0.1"
    
    # CORS (Allows React + Vite frontend access; no wildcard "*" with credentials)
    CORS_ORIGINS: List[str] = [
        "https://learninglens-beige.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    
    # Database (Supabase PostgreSQL in production, SQLite for local backup/dev)
    DATABASE_URL: str = f"sqlite:///{DATA_DIR.as_posix()}/app.db"

    # Supabase Storage
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "learnlens-ai"

    # YouTube cookies (Netscape format) for yt-dlp in cloud environments
    YOUTUBE_COOKIES: str = ""

    # Remote local YouTube worker configuration
    WORKER_API_TOKEN: str = ""
    USE_REMOTE_YOUTUBE_WORKER: bool = False
    WORKER_LEASE_SECONDS: int = 300
    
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
    USE_LOCAL_FASTER_WHISPER: bool = False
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
    LOCAL_EMBEDDING_VERSION: str = "2"
    
    # JWT Authentication (must be set via SECRET_KEY env var in production)
    SECRET_KEY: str = "learnlens-development-only-secret-key-not-for-production"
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
        """Return a normalized SQLAlchemy URL for PostgreSQL (Neon) or SQLite."""
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql"):
            return url
        if not url.startswith("sqlite"):
            raise ValueError("DATABASE_URL must be PostgreSQL (postgresql://...) or SQLite (sqlite:///...).")
        if url.startswith("sqlite:///./"):
            rel = url[len("sqlite:///./"):]
            abs_path = (self.BASE_DIR / rel).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_path.as_posix()}"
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

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    def validate_security(self) -> None:
        """Validate security configuration at startup; fail fast in production."""
        key = (self.SECRET_KEY or "").strip()
        if self.is_production:
            if not key or key.lower() in _INSECURE_SECRETS or len(key) < 32:
                raise RuntimeError(
                    "Invalid SECRET_KEY for production: set a strong random SECRET_KEY "
                    "(at least 32 characters) via environment variable."
                )
            if "*" in self.CORS_ORIGINS:
                raise RuntimeError(
                    "Invalid CORS_ORIGINS for production: wildcard '*' is not allowed "
                    "when allow_credentials=True."
                )
        elif not key:
            raise RuntimeError("SECRET_KEY must be configured for development.")


settings = Settings()
