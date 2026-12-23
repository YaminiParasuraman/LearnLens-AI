"""Supabase Storage service for private media objects."""

from contextlib import contextmanager
import logging
import mimetypes
import os
from pathlib import Path
import tempfile
from typing import Iterator, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


class SupabaseStorageService:
    """Reusable Supabase Storage abstraction."""

    def __init__(self) -> None:
        self._client = None

    @property
    def is_configured(self) -> bool:
        return bool(
            settings.SUPABASE_URL
            and settings.SUPABASE_SERVICE_ROLE_KEY
            and settings.SUPABASE_STORAGE_BUCKET
        )

    def _get_client(self):
        if self._client is None:
            if not self.is_configured:
                raise RuntimeError("Supabase Storage is not configured in environment variables.")
            from supabase import create_client

            self._client = create_client(
                settings.SUPABASE_URL,
                settings.SUPABASE_SERVICE_ROLE_KEY,
            )
        return self._client

    def _bucket(self):
        return self._get_client().storage.from_(settings.SUPABASE_STORAGE_BUCKET)

    def upload_file(
        self,
        local_path: str | Path,
        object_path: str,
        content_type: Optional[str] = None,
    ) -> str:
        path = Path(local_path)
        if not content_type:
            content_type, _ = mimetypes.guess_type(str(path))
        file_options = {"upsert": "true"}
        if content_type:
            file_options["content-type"] = content_type

        with open(path, "rb") as f:
            self._bucket().upload(
                path=object_path,
                file=f,
                file_options=file_options,
            )
        return object_path

    def upload_bytes(
        self,
        data: bytes,
        object_path: str,
        content_type: Optional[str] = None,
    ) -> str:
        file_options = {"upsert": "true"}
        if content_type:
            file_options["content-type"] = content_type
        self._bucket().upload(
            path=object_path,
            file=data,
            file_options=file_options,
        )
        return object_path

    def get_file_bytes(self, object_path: str) -> bytes:
        return self._bucket().download(object_path)

    def download_file(self, object_path: str, local_path: str | Path) -> Path:
        dest = Path(local_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = self.get_file_bytes(object_path)
        dest.write_bytes(data)
        return dest

    def delete_file(self, object_path: str) -> None:
        self._bucket().remove([object_path])

    def file_exists(self, object_path: str) -> bool:
        parent = str(Path(object_path).parent).replace("\\", "/")
        name = Path(object_path).name
        prefix = "" if parent in ("", ".") else parent
        limit = 100
        offset = 0
        try:
            while True:
                items = self._bucket().list(
                    path=prefix,
                    options={"limit": limit, "offset": offset},
                ) or []
                if any(item.get("name") == name for item in items):
                    return True
                if len(items) < limit:
                    return False
                offset += limit
        except Exception:
            return False

    def create_signed_url(self, object_path: str, expires_in: int = 3600) -> str:
        res = self._bucket().create_signed_url(object_path, expires_in)
        if isinstance(res, dict):
            return res.get("signedURL") or res.get("signedUrl") or ""
        return str(res)

    @contextmanager
    def temporary_local_file(self, object_path: str, suffix: str = "") -> Iterator[Path]:
        """Download a Supabase Storage object to a temp file and clean it up afterwards."""
        fd, tmp_path = tempfile.mkstemp(suffix=suffix, prefix="learnlens_supa_")
        os.close(fd)
        path = Path(tmp_path)
        try:
            self.download_file(object_path, path)
            yield path
        finally:
            try:
                if path.exists():
                    path.unlink()
            except OSError as exc:
                logger.warning("Failed to clean up temp file %s: %s", path, exc)


supabase_storage = SupabaseStorageService()
