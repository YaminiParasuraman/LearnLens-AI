import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app
from app.models.models import Base, Video, ProcessingJob
from app.services.job_queue import (
    enqueue_job,
    claim_next_job,
    complete_job,
    fail_or_retry_job,
    recover_stale_jobs,
)


def _make_session():
    tmp_dir = tempfile.mkdtemp(prefix="learnlens_jq_")
    db_path = Path(tmp_dir) / "jq.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    return Session(), engine


def test_enqueue_prevents_duplicate_and_atomic_claim_works():
    db, engine = _make_session()
    try:
        video = Video(
            title="Queue Lecture",
            filename="q.mp4",
            file_path="q.mp4",
            file_size=100,
            mime_type="video/mp4",
            status="Uploaded",
            frame_interval=10,
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        j1 = enqueue_job(db, video.id, max_retries=2)
        j2 = enqueue_job(db, video.id, max_retries=2)
        assert j1.id == j2.id

        claimed = claim_next_job(db)
        assert claimed is not None
        assert claimed.id == j1.id
        assert claimed.status == "processing"

        # Second claim must return None (no duplicate execution)
        assert claim_next_job(db) is None

        complete_job(db, claimed.id)
        db.refresh(claimed)
        assert claimed.status == "completed"
        assert claimed.progress_percent == 100
    finally:
        db.close()
        engine.dispose()


def test_retry_and_stale_job_recovery():
    db, engine = _make_session()
    try:
        video = Video(
            title="Retry Lecture",
            filename="r.mp4",
            file_path="r.mp4",
            file_size=100,
            mime_type="video/mp4",
            status="Uploaded",
            frame_interval=10,
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        job = enqueue_job(db, video.id, max_retries=2)
        claimed = claim_next_job(db)
        assert claimed is not None

        # Simulate stale heartbeat
        claimed.last_heartbeat_at = datetime.utcnow() - timedelta(seconds=600)
        db.commit()

        recovered = recover_stale_jobs(db, stale_after_seconds=300)
        assert recovered == 1
        db.refresh(claimed)
        assert claimed.status == "retry_scheduled"
        assert claimed.retry_count == 1

        # Claim again and fail -> exceeds max_retries=2 -> failed
        claimed2 = claim_next_job(db)
        assert claimed2 is not None
        final_status = fail_or_retry_job(db, claimed2.id, "FFmpeg error")
        assert final_status == "failed"
    finally:
        db.close()
        engine.dispose()


def test_health_endpoint_reports_db_disk_and_queue():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("healthy", "degraded")
    assert "database" in data
    assert "disk_free_gb" in data
    assert "job_queue" in data
