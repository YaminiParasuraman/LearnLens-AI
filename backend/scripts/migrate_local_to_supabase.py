"""Non-destructive migration script: Local uploads/ & frames/ -> Supabase Storage + DB key sync.

Usage:
    python scripts/migrate_local_to_supabase.py
"""

import mimetypes
import sys
from pathlib import Path
from typing import Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.models import Video, VideoFrame
from app.services.supabase_storage import supabase_storage


def _resolve_local_video(video: Video, upload_dir: Path) -> Path | None:
    if video.file_path:
        p = Path(video.file_path)
        if p.is_file():
            return p
        candidate = upload_dir / p.name
        if candidate.is_file():
            return candidate
    if video.filename:
        candidate = upload_dir / video.filename
        if candidate.is_file():
            return candidate
    return None


def _resolve_local_frame(frame: VideoFrame, frames_dir: Path) -> Path | None:
    if frame.file_path:
        p = Path(frame.file_path)
        if p.is_file():
            return p
    if frame.filename:
        matches = list(frames_dir.rglob(f"{frame.video_id}/{frame.filename}"))
        if matches and matches[0].is_file():
            return matches[0]
        direct = frames_dir / str(frame.video_id) / frame.filename
        if direct.is_file():
            return direct
    return None


def migrate_media(db, upload_dir: Path, frames_dir: Path) -> Tuple[int, int, int]:
    uploaded = 0
    skipped = 0
    failed = 0

    for video in db.query(Video).all():
        if not video.file_path or video.file_path.startswith(("http://", "https://", "uploads/")):
            skipped += 1
            continue
        local_path = _resolve_local_video(video, upload_dir)
        if not local_path:
            print(f"[ERROR] Missing local video file for video_id={video.id}")
            failed += 1
            continue
        object_key = f"uploads/{video.id}_{local_path.name}"
        try:
            if not supabase_storage.file_exists(object_key):
                ctype, _ = mimetypes.guess_type(str(local_path))
                supabase_storage.upload_file(local_path, object_key, content_type=ctype or "video/mp4")
            if not supabase_storage.file_exists(object_key):
                raise RuntimeError("Upload verification failed")
            video.file_path = object_key
            db.commit()
            uploaded += 1
        except Exception as exc:
            db.rollback()
            print(f"[ERROR] Video migration failed video_id={video.id}: {exc}")
            failed += 1

    for frame in db.query(VideoFrame).all():
        if not frame.file_path or frame.file_path.startswith("frames/"):
            skipped += 1
            continue
        local_path = _resolve_local_frame(frame, frames_dir)
        if not local_path:
            print(f"[ERROR] Missing local frame file for frame_id={frame.id}")
            failed += 1
            continue
        object_key = f"frames/{frame.video_id}/{local_path.name}"
        try:
            if not supabase_storage.file_exists(object_key):
                supabase_storage.upload_file(local_path, object_key, content_type="image/jpeg")
            if not supabase_storage.file_exists(object_key):
                raise RuntimeError("Upload verification failed")
            frame.file_path = object_key
            db.commit()
            uploaded += 1
        except Exception as exc:
            db.rollback()
            print(f"[ERROR] Frame migration failed frame_id={frame.id}: {exc}")
            failed += 1

    return uploaded, skipped, failed


def main() -> int:
    if not supabase_storage.is_configured:
        print("[ERROR] Supabase Storage is not configured.")
        return 1
    db = SessionLocal()
    try:
        up, skip, fail = migrate_media(db, Path(settings.UPLOAD_DIR), Path(settings.FRAMES_DIR))
        print(f"[DONE] uploaded={up}, skipped={skip}, failed={fail}")
        return 1 if fail > 0 else 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
