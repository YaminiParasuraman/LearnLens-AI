import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.models.models import Base, User
from scripts.migrate_sqlite_to_supabase import migrate


def test_migrate_raises_on_destination_row_count_mismatch():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src_path = Path(tmp) / "src.db"
        src_engine = create_engine(f"sqlite:///{src_path}")
        Base.metadata.create_all(bind=src_engine)
        with src_engine.begin() as conn:
            conn.execute(
                User.__table__.insert().values(
                    id=1, email="a@example.com", full_name="A", hashed_password="x"
                )
            )
        src_engine.dispose()

        mock_dst_conn = MagicMock()
        mock_dst_conn.execute.return_value.fetchall.return_value = []
        mock_dst_conn.execute.return_value.scalar.return_value = 0  # dest_count < source_count

        mock_dst_engine = MagicMock()
        mock_dst_engine.begin.return_value.__enter__.return_value = mock_dst_conn
        mock_dst_engine.connect.return_value.__enter__.return_value = mock_dst_conn

        with patch("scripts.migrate_sqlite_to_supabase.create_engine") as mock_ce, \
             patch("scripts.migrate_sqlite_to_supabase.Base.metadata.create_all"):
            mock_ce.side_effect = [create_engine(f"sqlite:///{src_path}"), mock_dst_engine]
            with pytest.raises(RuntimeError, match="Verification failed for users: source=1, dest_total=0"):
                migrate(src_path, "postgresql://user:pass@localhost:5432/db")


def test_migrate_skips_existing_ids_and_passes_count_check():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src_path = Path(tmp) / "src.db"
        src_engine = create_engine(f"sqlite:///{src_path}")
        Base.metadata.create_all(bind=src_engine)
        with src_engine.begin() as conn:
            conn.execute(
                User.__table__.insert().values(
                    id=1, email="a@example.com", full_name="A", hashed_password="x"
                )
            )
        src_engine.dispose()

        mock_dst_conn = MagicMock()
        mock_dst_conn.execute.return_value.fetchall.return_value = [(1,)]  # already exists
        mock_dst_conn.execute.return_value.scalar.return_value = 1

        mock_dst_engine = MagicMock()
        mock_dst_engine.begin.return_value.__enter__.return_value = mock_dst_conn
        mock_dst_engine.connect.return_value.__enter__.return_value = mock_dst_conn

        with patch("scripts.migrate_sqlite_to_supabase.create_engine") as mock_ce, \
             patch("scripts.migrate_sqlite_to_supabase.Base.metadata.create_all"):
            mock_ce.side_effect = [create_engine(f"sqlite:///{src_path}"), mock_dst_engine]
            rc = migrate(src_path, "postgresql://user:pass@localhost:5432/db")
            assert rc == 0
