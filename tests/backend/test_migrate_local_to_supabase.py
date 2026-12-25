import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.models.models import Base, Video, VideoFrame
from scripts.migrate_local_to_supabase import migrate_media


def test_migrate_media_updates_db_paths_and_is_idempotent():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        uploads = root / "uploads"
        frames = root / "frames"
        (uploads).mkdir()
        (frames / "user1" / "10").mkdir(parents=True)

        vid_file = uploads / "lec.mp4"
        vid_file.write_bytes(b"mp4")
        frm_file = frames / "user1" / "10" / "frame_001.jpg"
        frm_file.write_bytes(b"jpg")

        engine = create_engine(f"sqlite:///{root / 'test.db'}")
        Base.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine)
        db = Session()

        db.add(Video(id=10, title="Lec", filename="lec.mp4", file_path=str(vid_file), file_size=3, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.add(VideoFrame(id=1, video_id=10, frame_index=0, timestamp=0.0, timestamp_formatted="00:00", filename="frame_001.jpg", file_path=str(frm_file)))
        db.commit()

        uploaded_keys = set()
        with patch("scripts.migrate_local_to_supabase.supabase_storage") as mock_supa:
            mock_supa.file_exists.side_effect = lambda k: k in uploaded_keys
            mock_supa.upload_file.side_effect = lambda p, k, content_type=None: uploaded_keys.add(k) or k

            up, skip, fail = migrate_media(db, uploads, frames)
            assert (up, skip, fail) == (2, 0, 0)
            assert db.query(Video).get(10).file_path == "uploads/10_lec.mp4"
            assert db.query(VideoFrame).get(1).file_path == "frames/10/frame_001.jpg"

            # Rerun should skip both
            up2, skip2, fail2 = migrate_media(db, uploads, frames)
            assert (up2, skip2, fail2) == (0, 2, 0)

        db.close()
        engine.dispose()


def test_duplicate_filenames_get_distinct_keys():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        uploads = root / "uploads"
        frames = root / "frames"
        (uploads / "u1").mkdir(parents=True)
        (uploads / "u2").mkdir(parents=True)
        frames.mkdir()
        f1 = uploads / "u1" / "clip.mp4"
        f2 = uploads / "u2" / "clip.mp4"
        f1.write_bytes(b"v1")
        f2.write_bytes(b"v2")

        engine = create_engine(f"sqlite:///{root / 'test.db'}")
        Base.metadata.create_all(bind=engine)
        db = sessionmaker(bind=engine)()
        db.add(Video(id=1, title="V1", filename="clip.mp4", file_path=str(f1), file_size=2, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.add(Video(id=2, title="V2", filename="clip.mp4", file_path=str(f2), file_size=2, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.commit()

        uploaded_keys = set()
        with patch("scripts.migrate_local_to_supabase.supabase_storage") as mock_supa:
            mock_supa.file_exists.side_effect = lambda k: k in uploaded_keys
            mock_supa.upload_file.side_effect = lambda p, k, content_type=None: uploaded_keys.add(k) or k
            up, skip, fail = migrate_media(db, uploads, frames)
            assert (up, skip, fail) == (2, 0, 0)
            assert db.query(Video).get(1).file_path == "uploads/1_clip.mp4"
            assert db.query(Video).get(2).file_path == "uploads/2_clip.mp4"
        db.close()
        engine.dispose()


def test_missing_local_file_reports_failure_and_preserves_db():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        uploads = root / "uploads"
        frames = root / "frames"
        uploads.mkdir()
        frames.mkdir()

        engine = create_engine(f"sqlite:///{root / 'test.db'}")
        Base.metadata.create_all(bind=engine)
        db = sessionmaker(bind=engine)()
        db.add(Video(id=5, title="Missing", filename="none.mp4", file_path="/nonexistent/none.mp4", file_size=2, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.commit()

        with patch("scripts.migrate_local_to_supabase.supabase_storage"):
            up, skip, fail = migrate_media(db, uploads, frames)
            assert (up, skip, fail) == (0, 0, 1)
            assert db.query(Video).get(5).file_path == "/nonexistent/none.mp4"
        db.close()
        engine.dispose()


def test_migrate_media_leaves_db_unchanged_on_upload_failure():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        uploads = root / "uploads"
        frames = root / "frames"
        uploads.mkdir()
        frames.mkdir()
        vid_file = uploads / "fail.mp4"
        vid_file.write_bytes(b"mp4")

        engine = create_engine(f"sqlite:///{root / 'test.db'}")
        Base.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine)
        db = Session()
        db.add(Video(id=11, title="Fail", filename="fail.mp4", file_path=str(vid_file), file_size=3, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.commit()

        with patch("scripts.migrate_local_to_supabase.supabase_storage") as mock_supa:
            mock_supa.file_exists.return_value = False
            mock_supa.upload_file.side_effect = RuntimeError("Network error")

            up, skip, fail = migrate_media(db, uploads, frames)
            assert (up, skip, fail) == (0, 0, 1)
            assert db.query(Video).get(11).file_path == str(vid_file)

        db.close()
        engine.dispose()


def test_duplicate_filenames_get_distinct_keys():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        uploads = root / "uploads"
        frames = root / "frames"
        (uploads / "u1").mkdir(parents=True)
        (uploads / "u2").mkdir(parents=True)
        frames.mkdir()
        f1 = uploads / "u1" / "clip.mp4"
        f2 = uploads / "u2" / "clip.mp4"
        f1.write_bytes(b"v1")
        f2.write_bytes(b"v2")

        engine = create_engine(f"sqlite:///{root / 'test.db'}")
        Base.metadata.create_all(bind=engine)
        db = sessionmaker(bind=engine)()
        db.add(Video(id=1, title="V1", filename="clip.mp4", file_path=str(f1), file_size=2, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.add(Video(id=2, title="V2", filename="clip.mp4", file_path=str(f2), file_size=2, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.commit()

        uploaded_keys = set()
        with patch("scripts.migrate_local_to_supabase.supabase_storage") as mock_supa:
            mock_supa.file_exists.side_effect = lambda k: k in uploaded_keys
            mock_supa.upload_file.side_effect = lambda p, k, content_type=None: uploaded_keys.add(k) or k
            up, skip, fail = migrate_media(db, uploads, frames)
            assert (up, skip, fail) == (2, 0, 0)
            assert db.query(Video).get(1).file_path == "uploads/1_clip.mp4"
            assert db.query(Video).get(2).file_path == "uploads/2_clip.mp4"
        db.close()
        engine.dispose()


def test_missing_local_file_reports_failure_and_preserves_db():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        uploads = root / "uploads"
        frames = root / "frames"
        uploads.mkdir()
        frames.mkdir()

        engine = create_engine(f"sqlite:///{root / 'test.db'}")
        Base.metadata.create_all(bind=engine)
        db = sessionmaker(bind=engine)()
        db.add(Video(id=5, title="Missing", filename="none.mp4", file_path="/nonexistent/none.mp4", file_size=2, mime_type="video/mp4", status="Completed", frame_interval=10))
        db.commit()

        with patch("scripts.migrate_local_to_supabase.supabase_storage"):
            up, skip, fail = migrate_media(db, uploads, frames)
            assert (up, skip, fail) == (0, 0, 1)
            assert db.query(Video).get(5).file_path == "/nonexistent/none.mp4"
        db.close()
        engine.dispose()
