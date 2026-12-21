import shutil
import sqlite3
import tempfile
from pathlib import Path


def test_wal_safe_sqlite_and_media_backup_restore():
    with tempfile.TemporaryDirectory(prefix="learnlens_backup_") as tmp:
        root = Path(tmp)
        src_db = root / "app.db"
        uploads_dir = root / "uploads"
        frames_dir = root / "frames"
        uploads_dir.mkdir()
        frames_dir.mkdir()
        (uploads_dir / "lecture.mp4").write_bytes(b"fake-mp4-data")
        (frames_dir / "frame_001.jpg").write_bytes(b"fake-jpg-data")

        # Create WAL-mode SQLite DB with uncommitted WAL data
        conn = sqlite3.connect(src_db)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT);")
        conn.execute("INSERT INTO items (name) VALUES ('wal-row');")
        conn.commit()

        # Perform WAL-safe online backup
        backup_dir = root / "backup_20261221"
        backup_dir.mkdir()
        backup_db = backup_dir / "app.db"
        dst_conn = sqlite3.connect(backup_db)
        conn.backup(dst_conn)
        dst_conn.close()
        conn.close()

        shutil.copytree(uploads_dir, backup_dir / "uploads")
        shutil.copytree(frames_dir, backup_dir / "frames")

        # Verify restored DB & files in separate restore dir
        restore_db = root / "restored.db"
        shutil.copy2(backup_db, restore_db)
        r_conn = sqlite3.connect(restore_db)
        integrity = r_conn.execute("PRAGMA integrity_check;").fetchone()[0]
        rows = r_conn.execute("SELECT name FROM items;").fetchall()
        r_conn.close()

        assert integrity == "ok"
        assert rows == [("wal-row",)]
        assert (backup_dir / "uploads" / "lecture.mp4").read_bytes() == b"fake-mp4-data"
        assert (backup_dir / "frames" / "frame_001.jpg").read_bytes() == b"fake-jpg-data"
