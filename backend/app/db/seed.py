import json
import secrets
import logging
import subprocess
from pathlib import Path
from sqlalchemy.orm import Session
from app.models.models import Video, Transcript, Conversation, Message, StudyNote, Quiz, VideoFrame, TranscriptChunk, User
from app.core.config import settings
from app.core.security import hash_password
from app.utils.ffmpeg import get_ffmpeg_binary, extract_frames
from app.services.rag_service import rag_service

logger = logging.getLogger(__name__)


def ensure_demo_media_files(db: Session, video_id: int, video_path: Path):
    """
    Ensures that a playable synthetic video and extracted frames physically exist on disk
    for the demo video, so streaming and frame inspection endpoints never return 404.
    """
    video_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 1. Create a lightweight sample lecture video with audio if missing
    if not video_path.exists() or video_path.stat().st_size == 0:
        try:
            ffmpeg = get_ffmpeg_binary()
            cmd = [
                ffmpeg, "-y",
                "-f", "lavfi", "-i", "testsrc=duration=60:size=640x360:rate=15",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=60",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "35",
                "-c:a", "aac", "-b:a", "32k",
                "-pix_fmt", "yuv420p",
                str(video_path)
            ]
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            logger.info(f"Generated demo video file at {video_path}")
        except Exception as e:
            logger.warning(f"Could not generate demo video with FFmpeg: {e}")

    # 2. Extract frames into frames directory
    frames_dir = settings.frames_path / str(video_id)
    frames_dir.mkdir(parents=True, exist_ok=True)
    
    if video_path.exists():
        existing_frame_files = list(frames_dir.glob("frame_*.jpg"))
        if not existing_frame_files:
            try:
                extract_frames(video_path, frames_dir, interval_seconds=30, max_width=640)
                logger.info(f"Extracted frames for demo video {video_id}")
            except Exception as e:
                logger.warning(f"Could not extract demo frames: {e}")

    # 3. Update frame records in database with actual file paths
    frame_files = sorted(frames_dir.glob("frame_*.jpg"))
    db_frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.frame_index.asc()).all()
    for idx, f_file in enumerate(frame_files):
        if idx < len(db_frames):
            db_frames[idx].filename = f_file.name
            db_frames[idx].file_path = str(f_file.resolve())
    db.commit()


def seed_initial_data_if_empty(db: Session):
    """Populates realistic initial data if the database is newly initialized, or fixes missing demo media."""
    # Seed initial test user if none exists
    existing_user = db.query(User).filter(User.email == "student@learnlens.ai").first()
    if not existing_user:
        demo_user = User(
            full_name="Alex Mercer",
            email="student@learnlens.ai",
            hashed_password=hash_password(secrets.token_urlsafe(24)),
            is_active=1
        )
        db.add(demo_user)
        db.commit()
        logger.info("Seeded initial student demo user (student@learnlens.ai)")

    demo_video_path = (settings.upload_path / "lecture_ml_intro.mp4").resolve()
    
    existing_video = db.query(Video).filter(Video.title == "Introduction to Machine Learning").first()
    if existing_video:
        # Fix file_path if it was stored as relative and ensure media files exist
        if existing_video.file_path != str(demo_video_path) or not Path(existing_video.file_path).exists():
            existing_video.file_path = str(demo_video_path)
            existing_video.status = "Completed"
            db.commit()
        ensure_demo_media_files(db, existing_video.id, demo_video_path)
        if db.query(TranscriptChunk).filter(TranscriptChunk.video_id == existing_video.id).count() == 0:
            rag_service.index_video_transcripts(existing_video.id, db)
        return

    # Seed Video
    demo_video = Video(
        title="Introduction to Machine Learning",
        filename="lecture_ml_intro.mp4",
        file_path=str(demo_video_path),
        file_size=711_150,
        mime_type="video/mp4",
        duration=60.0,
        status="Completed"
    )
    db.add(demo_video)
    db.flush()

    # Seed Transcripts
    transcripts = [
        Transcript(
            video_id=demo_video.id,
            segment_id="#100",
            start_time=0.0,
            end_time=25.0,
            text="Welcome everyone. In this lecture, we explore the core principles of Introduction to Machine Learning."
        ),
        Transcript(
            video_id=demo_video.id,
            segment_id="#101",
            start_time=25.0,
            end_time=50.0,
            text="Let us examine the architectural overview and how individual components interact."
        ),
        Transcript(
            video_id=demo_video.id,
            segment_id="#102",
            start_time=50.0,
            end_time=60.0,
            text="Notice the specific input signals and data transformations highlighted on this slide."
        )
    ]
    db.add_all(transcripts)

    # Seed Conversation & Messages
    conv = Conversation(
        video_id=demo_video.id,
        title="Neural Network Structure Discussion"
    )
    db.add(conv)
    db.flush()

    messages = [
        Message(
            conversation_id=conv.id,
            sender="user",
            text="What are the three layers of a neural network?"
        ),
        Message(
            conversation_id=conv.id,
            sender="assistant",
            text="A neural network consists of an input layer, hidden layers, and an output layer.",
            evidence_timestamp="00:30 – 01:00",
            evidence_text="Teacher's visual demonstration shows the input, hidden, and output layers."
        )
    ]
    db.add_all(messages)

    # Seed Study Notes
    notes = [
        StudyNote(
            video_id=demo_video.id,
            title="1. Neural Networks Overview",
            description="Structure and working principle of interconnected nodes...",
            timestamp="00:00"
        ),
        StudyNote(
            video_id=demo_video.id,
            title="2. Machine Learning Basics",
            description="Key concepts and layer operations...",
            timestamp="00:30"
        )
    ]
    db.add_all(notes)

    # Seed Quizzes
    quiz = Quiz(
        video_id=demo_video.id,
        question="1. What is a neural network?",
        options=json.dumps([
            {"id": "A", "text": "A computer game"},
            {"id": "B", "text": "A model inspired by the brain"},
            {"id": "C", "text": "A type of database"}
        ]),
        correct_answer="B",
        explanation="Neural networks are computational models inspired by biological neural networks in the human brain."
    )
    db.add(quiz)

    # Seed Video Frames (00:00, 00:30)
    frames = [
        VideoFrame(video_id=demo_video.id, frame_index=1, timestamp=0.0, timestamp_formatted="00:00", filename="frame_0001.jpg", file_path=""),
        VideoFrame(video_id=demo_video.id, frame_index=2, timestamp=30.0, timestamp_formatted="00:30", filename="frame_0002.jpg", file_path="")
    ]
    db.add_all(frames)
    db.commit()

    # Create physical files on disk
    ensure_demo_media_files(db, demo_video.id, demo_video_path)
    rag_service.index_video_transcripts(demo_video.id, db)
