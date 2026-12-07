import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
from app.models.models import Video, VideoFrame
from app.services.rag_service import rag_service
from app.services.video_processor import VideoProcessorService
from app.utils.ffmpeg import FrameExtractionError, format_seconds


class VideoProcessorPartialFrameTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="video-frame-persistence-")
        self.root = Path(self.temp_dir.name)
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.video_id = self._create_video()
        self.processor = VideoProcessorService()

    def tearDown(self):
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _create_video(self):
        db = self.session_factory()
        try:
            video = Video(
                title="Frame persistence test",
                filename="source.mp4",
                file_path=str(self.root / "source.mp4"),
                file_size=0,
                mime_type="video/mp4",
                status="Processing",
                frames_status="processing",
                frame_interval=5,
            )
            db.add(video)
            db.commit()
            return video.id
        finally:
            db.close()

    def _frame(self, index, image_path, interval=5):
        return {
            "frame_index": index,
            "timestamp": float((index - 1) * interval),
            "timestamp_formatted": format_seconds((index - 1) * interval),
            "filename": image_path.name,
            "file_path": str(image_path),
        }

    def _run_local_frame_failure(self, frames_dir, frame_indexes):
        metadata = []
        for index in frame_indexes:
            image_path = frames_dir / f"frame_{index:04d}.jpg"
            image_path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (16, 16), "purple").save(image_path)
            metadata.append(self._frame(index, image_path))

        with (
            patch("app.services.video_processor.SessionLocal", self.session_factory),
            patch.object(settings, "FRAMES_DIR", str(self.root / "frames")),
            patch(
                "app.services.video_processor.extract_frames",
                side_effect=FrameExtractionError(
                    "FFmpeg was interrupted",
                    frames_metadata=metadata,
                    return_code=-2,
                ),
            ),
        ):
            self.processor._process_local_frames(
                self.video_id,
                self.root / "source.mp4",
                60,
                5,
            )

    def test_partial_frames_are_saved_without_clearing_successful_metadata(self):
        frames_dir = self.root / "frames" / "global" / str(self.video_id)
        self._run_local_frame_failure(frames_dir, [1, 2])

        db = self.session_factory()
        try:
            frame = (
                db.query(VideoFrame)
                .filter_by(video_id=self.video_id, frame_index=1)
                .one()
            )
            frame.ocr_text = "previously extracted text"
            frame.ocr_status = "ready"
            db.commit()
        finally:
            db.close()

        self._run_local_frame_failure(frames_dir, [1])

        db = self.session_factory()
        try:
            frames = (
                db.query(VideoFrame)
                .filter_by(video_id=self.video_id)
                .order_by(VideoFrame.frame_index)
                .all()
            )
            video = db.query(Video).filter_by(id=self.video_id).one()
            self.assertEqual([frame.frame_index for frame in frames], [1, 2])
            self.assertEqual(frames[0].ocr_text, "previously extracted text")
            self.assertEqual(frames[0].ocr_status, "ready")
            self.assertEqual(video.frames_status, "failed")
            self.assertTrue(all(Path(frame.file_path).is_file() for frame in frames))
        finally:
            db.close()

    def test_successful_retry_marks_frames_ready_and_persists_metadata(self):
        frames_dir = self.root / "frames" / "global" / str(self.video_id)
        frame_metadata = []
        for index in [1, 2]:
            image_path = frames_dir / f"frame_{index:04d}.jpg"
            image_path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (16, 16), "orange").save(image_path)
            frame_metadata.append(self._frame(index, image_path))

        with (
            patch("app.services.video_processor.SessionLocal", self.session_factory),
            patch.object(settings, "FRAMES_DIR", str(self.root / "frames")),
            patch(
                "app.services.video_processor.extract_frames",
                return_value=frame_metadata,
            ),
            patch.object(rag_service, "index_video_frames"),
        ):
            self.processor._process_local_frames(
                self.video_id,
                self.root / "source.mp4",
                60,
                5,
                retry_failed=True,
            )

        db = self.session_factory()
        try:
            frames = db.query(VideoFrame).filter_by(video_id=self.video_id).all()
            video = db.query(Video).filter_by(id=self.video_id).one()
            self.assertEqual(len(frames), 2)
            self.assertEqual(video.frames_status, "ready")
            self.assertTrue(all(Path(frame.file_path).is_file() for frame in frames))
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
