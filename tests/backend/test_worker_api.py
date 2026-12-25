from datetime import datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.main import app
from app.models.models import ProcessingJob, Transcript, Video, VideoFrame

Base.metadata.create_all(bind=engine)


def _create_youtube_job():
    db = SessionLocal()
    try:
        video = Video(
            title="Test YT",
            filename="youtube_dQw4w9WgXcQ",
            file_path="https://youtu.be/dQw4w9WgXcQ",
            file_size=0,
            mime_type="video/youtube",
            source_url="https://youtu.be/dQw4w9WgXcQ",
            status="Processing",
            transcript_status="pending",
            frames_status="pending",
            frame_interval=10,
        )
        db.add(video)
        db.commit()
        db.refresh(video)

        job = ProcessingJob(
            video_id=video.id,
            status="queued",
            current_stage="Waiting for local YouTube worker",
            progress_percent=0,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return video.id, job.id
    finally:
        db.close()


def test_worker_auth(monkeypatch):
    app.state.startup_ready = True
    app.state.startup_error = None
    client = TestClient(app)

    monkeypatch.setattr(settings, "WORKER_API_TOKEN", "")
    r = client.post("/api/worker/jobs/claim", json={"worker_id": "w1"})
    assert r.status_code == 503

    monkeypatch.setattr(settings, "WORKER_API_TOKEN", "super-secret-token")
    r = client.post("/api/worker/jobs/claim", json={"worker_id": "w1"})
    assert r.status_code == 401

    r = client.post(
        "/api/worker/jobs/claim",
        json={"worker_id": "w1"},
        headers={"X-Worker-Token": "wrong-token"},
    )
    assert r.status_code == 401


def test_claim_heartbeat_complete_and_lease_expiry(monkeypatch):
    app.state.startup_ready = True
    app.state.startup_error = None
    monkeypatch.setattr(settings, "WORKER_API_TOKEN", "super-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer super-secret-token"}

    video_id, job_id = _create_youtube_job()

    # Worker 1 claims
    r1 = client.post("/api/worker/jobs/claim", json={"worker_id": "worker-1"}, headers=headers)
    assert r1.status_code == 200
    assert r1.json()["job"]["job_id"] == job_id

    # Worker 2 gets None
    r2 = client.post("/api/worker/jobs/claim", json={"worker_id": "worker-2"}, headers=headers)
    assert r2.status_code == 200
    assert r2.json()["job"] is None

    # Wrong worker cannot heartbeat
    r_bad = client.post(
        f"/api/worker/jobs/{job_id}/heartbeat",
        json={"worker_id": "worker-2", "progress_percent": 50},
        headers=headers,
    )
    assert r_bad.status_code == 403

    # Owner worker can heartbeat
    r_hb = client.post(
        f"/api/worker/jobs/{job_id}/heartbeat",
        json={"worker_id": "worker-1", "progress_percent": 50, "current_stage": "Transcribing"},
        headers=headers,
    )
    assert r_hb.status_code == 200

    # Complete job
    with patch("app.api.v1.endpoints.worker.rag_service.index_video_transcripts") as mock_index, \
         patch("app.api.v1.endpoints.worker.rag_service.index_video_frames") as mock_frames:
        r_done = client.post(
            f"/api/worker/jobs/{job_id}/complete",
            json={
                "worker_id": "worker-1",
                "title": "Updated YT Title",
                "duration": 120.0,
                "segments": [
                    {"start_time": 0.0, "end_time": 5.0, "text": "Hello world", "source_type": "youtube_captions"}
                ],
                "frames": [
                    {"frame_number": 1, "timestamp_seconds": 0.0, "filename": "frame_0001.jpg", "storage_key": f"frames/{video_id}/frame_0001.jpg"}
                ],
            },
            headers=headers,
        )
    assert r_done.status_code == 200
    assert r_done.json()["status"] == "completed"
    mock_index.assert_called_once()


def test_fail_and_lease_expiry_requeue(monkeypatch):
    app.state.startup_ready = True
    app.state.startup_error = None
    monkeypatch.setattr(settings, "WORKER_API_TOKEN", "super-secret-token")
    client = TestClient(app)
    headers = {"X-Worker-Token": "super-secret-token"}

    _, job_id = _create_youtube_job()
    r1 = client.post("/api/worker/jobs/claim", json={"worker_id": "worker-1"}, headers=headers)
    assert r1.json()["job"]["job_id"] == job_id

    # Fail once -> re-queued
    r_fail = client.post(
        f"/api/worker/jobs/{job_id}/fail",
        json={"worker_id": "worker-1", "error_message": "Temporary network error"},
        headers=headers,
    )
    assert r_fail.status_code == 200
    assert r_fail.json()["status"] == "queued"

    # Worker 2 claims, then lease expires
    r2 = client.post("/api/worker/jobs/claim", json={"worker_id": "worker-2"}, headers=headers)
    assert r2.json()["job"]["job_id"] == job_id

    db = SessionLocal()
    try:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        job.lease_expires_at = datetime.utcnow() - timedelta(seconds=10)
        db.commit()
    finally:
        db.close()

    # Worker 3 re-claims expired job
    r3 = client.post("/api/worker/jobs/claim", json={"worker_id": "worker-3"}, headers=headers)
    assert r3.status_code == 200
    assert r3.json()["job"]["job_id"] == job_id


def test_complete_uploads_frame_bytes_to_supabase_when_configured(monkeypatch):
    import base64
    app.state.startup_ready = True
    app.state.startup_error = None
    monkeypatch.setattr(settings, "WORKER_API_TOKEN", "super-secret-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer super-secret-token"}

    video_id, job_id = _create_youtube_job()
    r1 = client.post("/api/worker/jobs/claim", json={"worker_id": "worker-sb"}, headers=headers)
    assert r1.status_code == 200

    b64_img = base64.b64encode(b"fake-jpeg-data").decode("ascii")
    with patch("app.api.v1.endpoints.worker.supabase_storage") as mock_storage, \
         patch("app.api.v1.endpoints.worker.rag_service.index_video_transcripts"), \
         patch("app.api.v1.endpoints.worker.rag_service.index_video_frames"):
        mock_storage.is_configured = True
        r_done = client.post(
            f"/api/worker/jobs/{job_id}/complete",
            json={
                "worker_id": "worker-sb",
                "segments": [{"start_time": 0.0, "end_time": 2.0, "text": "Hi"}],
                "frames": [
                    {"frame_number": 1, "timestamp_seconds": 0.0, "filename": "frame_0001.jpg", "image_base64": b64_img}
                ],
            },
            headers=headers,
        )

    assert r_done.status_code == 200
    mock_storage.upload_bytes.assert_called_once_with(
        b"fake-jpeg-data",
        f"frames/{video_id}/frame_0001.jpg",
        content_type="image/jpeg",
    )
