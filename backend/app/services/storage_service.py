import logging
import sqlite3
from pathlib import Path
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


class LocalStorageService:
    """Persistent local file storage abstraction for uploaded videos, frames, and backups."""

    def __init__(
        self,
        upload_root: Optional[Path] = None,
        frames_root: Optional[Path] = None,
    ):
        self.upload_root = (upload_root or settings.upload_path).resolve()
        self.frames_root = (frames_root or settings.frames_path).resolve()
        self.upload_root.mkdir(parents=True, exist_ok=True)
        self.frames_root.mkdir(parents=True, exist_ok=True)

    def get_user_upload_dir(self, user_id: int) -> Path:
        path = (self.upload_root / f"user_{int(user_id)}").resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_user_frames_dir(self, user_id: int, video_id: Optional[int] = None) -> Path:
        base = self.frames_root / f"user_{int(user_id)}"
        if video_id is not None:
            base = base / f"video_{int(video_id)}"
        path = base.resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def resolve_safe_path(base_dir: Path, target_path: str | Path) -> Path:
        """Resolve a path safely within base_dir, rejecting path traversal."""
        base_resolved = Path(base_dir).resolve()
        candidate = Path(target_path)
        if not candidate.is_absolute():
            candidate = base_resolved / candidate
        resolved = candidate.resolve()
        if resolved != base_resolved and base_resolved not in resolved.parents:
            raise ValueError(f"Unsafe path outside storage root: {target_path}")
        return resolved

    @staticmethod
    def cleanup_file(file_path: str | Path) -> bool:
        """Remove a temporary or orphaned file safely without raising."""
        try:
            p = Path(file_path)
            if p.exists() and p.is_file():
                p.unlink()
                return True
        except Exception as exc:
            logger.warning("Failed to cleanup file %s: %s", file_path, exc)
        return False

    @staticmethod
    def backup_sqlite_db(source_db: Path, backup_db: Path) -> Path:
        """Create a consistent WAL-safe SQLite backup using sqlite3.Connection.backup()."""
        source_resolved = Path(source_db).resolve()
        backup_resolved = Path(backup_db).resolve()
        backup_resolved.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(source_resolved)) as src_conn:
            with sqlite3.connect(str(backup_resolved)) as dst_conn:
                src_conn.backup(dst_conn)
        return backup_resolved


storage_service = LocalStorageService()
