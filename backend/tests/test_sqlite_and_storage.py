import sqlite3
from pathlib import Path
import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import engine, migrate_db_columns
from app.services.storage_service import LocalStorageService


def test_database_url_supports_postgres_and_rejects_unknown_schemes():
    assert (
        Settings(DATABASE_URL="postgres://user:pass@localhost:5432/db", _env_file=None).sqlalchemy_database_url
        == "postgresql://user:pass@localhost:5432/db"
    )
    with pytest.raises(ValueError):
        _ = Settings(DATABASE_URL="mysql://user:pass@localhost:3306/db", _env_file=None).sqlalchemy_database_url


def test_sqlite_pragmas_foreign_keys_and_wal():
    with engine.connect() as conn:
        fk = conn.execute(text("PRAGMA foreign_keys;")).scalar()
        jm = conn.execute(text("PRAGMA journal_mode;")).scalar()
        assert fk == 1
        assert str(jm).lower() == "wal"


def test_migrate_db_columns_is_idempotent():
    from app.models.models import Base
    Base.metadata.create_all(bind=engine)
    migrate_db_columns()
    migrate_db_columns()
    migrate_db_columns()


def test_local_storage_service_path_traversal_and_backup(tmp_path: Path):
    uploads = tmp_path / "uploads"
    frames = tmp_path / "frames"
    svc = LocalStorageService(upload_root=uploads, frames_root=frames)

    user_dir = svc.get_user_upload_dir(7)
    assert user_dir.exists()
    safe = svc.resolve_safe_path(user_dir, "lecture.mp4")
    assert safe == (user_dir / "lecture.mp4").resolve()

    with pytest.raises(ValueError):
        svc.resolve_safe_path(user_dir, "../../etc/passwd")

    # WAL-safe SQLite backup
    src_db = tmp_path / "src.db"
    dst_db = tmp_path / "backups" / "dst.db"
    with sqlite3.connect(str(src_db)) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT);")
        conn.execute("INSERT INTO items (name) VALUES ('sample');")
        conn.commit()

    svc.backup_sqlite_db(src_db, dst_db)
    with sqlite3.connect(str(dst_db)) as conn:
        row = conn.execute("SELECT name FROM items WHERE id = 1;").fetchone()
        assert row == ("sample",)
