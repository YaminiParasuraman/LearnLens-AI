import uuid
from unittest.mock import patch
from app.db.session import SessionLocal, engine, migrate_db_columns
from app.models.models import Base, User, Video, ProcessingJob
from app.services.video_processor import video_processor


def test_recover_interrupted_jobs_requeues_processing_videos():
    Base.metadata.create_all(bind=engine)
    migrate_db_columns()
    db = SessionLocal()
    db.query(User).filter(User.email == "recovery_test@example.com").delete()
    db.commit()
    user = User(email=f"recovery_{uuid.uuid4().hex[:8]}@example.com", full_name="Recovery Tester", hashed_password="x")
    db.add(user)
    db.commit()
    db.refresh(user)

    video = Video(
        title="Interrupted Lecture",
        filename="interrupted.mp4",
        file_path="nonexistent.mp4",
        file_size=1024,
        mime_type="video/mp4",
        status="Processing",
        frame_interval=10,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    job = ProcessingJob(
        video_id=video.id,
        user_id=user.id,
        status="processing",
        current_stage="Extracting audio",
        progress_percent=35,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        with patch.object(video_processor, "process_video_task") as mock_task:
            count = video_processor.recover_interrupted_jobs()
            assert count >= 1
            mock_task.assert_any_call(video.id)

        db.refresh(job)
        db.refresh(video)
        assert job.status == "retry_scheduled"
        assert video.status == "Uploaded"
    finally:
        db.query(ProcessingJob).filter(ProcessingJob.id == job.id).delete()
        db.query(Video).filter(Video.id == video.id).delete()
        db.query(User).filter(User.id == user.id).delete()
        db.commit()
        db.close()
