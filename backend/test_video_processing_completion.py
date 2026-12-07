import unittest
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.models import (
    ProcessingJob,
    Transcript,
    TranscriptChunk,
    Video,
    VideoFrame,
)
from app.services.embedding_service import EMBEDDING_DIMENSION, serialize_embedding
from app.services.video_processor import VideoProcessorService
from app.utils.ffmpeg import get_ffmpeg_binary


class VideoProcessingCompletionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="video-processing-completion-")
        db_path = Path(self.temp_dir.name) / "test.db"
        self.engine = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.session = self.SessionLocal()
        self.processor = VideoProcessorService()

    def tearDown(self):
        self.session.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _create_video(self, **overrides):
        values = {
            "title": "Test lecture",
            "filename": "test.mp4",
            "file_path": "test.mp4",
            "file_size": 5,
            "mime_type": "video/mp4",
            "status": "Processing",
            "transcript_status": "ready",
            "frames_status": "ready",
            "embedding_status": "ready",
            "frame_interval": 5,
        }
        values.update(overrides)
        video = Video(**values)
        self.session.add(video)
        self.session.commit()
        return video

    def test_job_is_not_completed_when_transcript_and_frames_are_missing(self):
        video = self._create_video()

        completed, transcript_count, frame_count = (
            self.processor._finalize_processing_job(
                self.session,
                video.id,
                elapsed_seconds=3,
            )
        )

        self.session.refresh(video)
        job = (
            self.session.query(ProcessingJob)
            .filter(ProcessingJob.video_id == video.id)
            .one()
        )
        self.assertFalse(completed)
        self.assertEqual((transcript_count, frame_count), (0, 0))
        self.assertEqual(video.status, "Failed")
        self.assertEqual(video.transcript_status, "failed")
        self.assertEqual(video.frames_status, "failed")
        self.assertEqual(job.status, "failed")

    def test_job_completes_only_after_transcript_and_frame_rows_exist(self):
        video = self._create_video()
        self.session.add(Transcript(
            video_id=video.id,
            segment_id="#100",
            start_time=0,
            end_time=5,
            text="A saved transcript segment.",
        ))
        self.session.add(TranscriptChunk(
            video_id=video.id,
            chunk_index=0,
            start_time=0,
            end_time=5,
            timestamp_formatted="00:00 – 00:05",
            text="A saved transcript segment.",
            embedding=serialize_embedding(
                [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1),
                "A saved transcript segment.",
            ),
            embedding_status="ready",
        ))
        self.session.add(VideoFrame(
            video_id=video.id,
            frame_index=0,
            timestamp=0,
            timestamp_formatted="00:00",
            filename="frame_0001.jpg",
            file_path="frame_0001.jpg",
        ))
        self.session.commit()

        completed, transcript_count, frame_count = (
            self.processor._finalize_processing_job(
                self.session,
                video.id,
                elapsed_seconds=3,
            )
        )

        self.session.refresh(video)
        job = (
            self.session.query(ProcessingJob)
            .filter(ProcessingJob.video_id == video.id)
            .one()
        )
        self.assertTrue(completed)
        self.assertEqual((transcript_count, frame_count), (1, 1))
        self.assertEqual(video.status, "Completed")
        self.assertEqual(job.status, "completed")

    def test_initial_processing_saves_transcript_and_selected_interval_frames(self):
        source_path = Path(self.temp_dir.name) / "uploaded.mp4"
        result = subprocess.run(
            [
                get_ffmpeg_binary(),
                "-y",
                "-f", "lavfi",
                "-i", "color=c=blue:s=320x240:r=1:d=10",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-pix_fmt", "yuv420p",
                str(source_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.assertEqual(
            result.returncode,
            0,
            result.stderr.decode("utf-8", errors="replace")[-1000:],
        )
        video = self._create_video(
            file_path=str(source_path),
            duration=10,
            status="Uploaded",
            transcript_status="processing",
            frames_status="processing",
        )

        def fake_index_transcripts(video_id, db):
            chunk = TranscriptChunk(
                video_id=video_id,
                chunk_index=0,
                start_time=0,
                end_time=5,
                timestamp_formatted="00:00 – 00:05",
                text="A test transcript chunk.",
                embedding=serialize_embedding(
                    [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1),
                    "A test transcript chunk.",
                ),
                embedding_status="ready",
            )
            db.add(chunk)
            video = db.query(Video).filter(Video.id == video_id).first()
            video.embedding_status = "ready"
            db.commit()
            return [chunk]

        with (
            patch("app.services.video_processor.SessionLocal", self.SessionLocal),
            patch("app.services.video_processor.settings.FRAMES_DIR", self.temp_dir.name),
            patch("app.services.video_processor.get_video_duration", return_value=10),
            patch("app.services.video_processor.extract_audio"),
            patch(
                "app.services.video_processor.transcription_service.transcribe_audio",
                return_value=[
                    {
                        "segment_id": "#100",
                        "start_time": 0,
                        "end_time": 5,
                        "text": "First saved transcript segment.",
                    },
                    {
                        "segment_id": "#101",
                        "start_time": 5,
                        "end_time": 10,
                        "text": "Second saved transcript segment.",
                    },
                ],
            ),
            patch(
                "app.services.video_processor.rag_service.index_video_transcripts",
                side_effect=fake_index_transcripts,
            ),
            patch("app.services.video_processor.rag_service.index_video_frames"),
        ):
            self.processor._process_video(video.id, frame_interval=5)

        self.session.expire_all()
        self.assertEqual(
            self.session.query(Transcript)
            .filter(Transcript.video_id == video.id)
            .count(),
            2,
        )
        self.assertEqual(
            self.session.query(VideoFrame)
            .filter(VideoFrame.video_id == video.id)
            .count(),
            2,
        )
        self.assertEqual(
            [
                frame.timestamp
                for frame in self.session.query(VideoFrame)
                .filter(VideoFrame.video_id == video.id)
                .order_by(VideoFrame.frame_index)
                .all()
            ],
            [0, 5],
        )
        saved_frames = (
            self.session.query(VideoFrame)
            .filter(VideoFrame.video_id == video.id)
            .order_by(VideoFrame.frame_index)
            .all()
        )
        self.assertTrue(all(Path(frame.file_path).is_file() for frame in saved_frames))
        self.assertEqual(video.status, "Completed")
        job = (
            self.session.query(ProcessingJob)
            .filter(ProcessingJob.video_id == video.id)
            .one()
        )
        self.assertEqual(job.status, "completed")

    def test_youtube_processing_persists_transcript_and_valid_frames(self):
        source_path = Path(self.temp_dir.name) / "youtube-source.mp4"
        result = subprocess.run(
            [
                get_ffmpeg_binary(),
                "-y",
                "-f", "lavfi",
                "-i", "color=c=green:s=320x240:r=1:d=10",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-pix_fmt", "yuv420p",
                str(source_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.assertEqual(
            result.returncode,
            0,
            result.stderr.decode("utf-8", errors="replace")[-1000:],
        )
        video = self._create_video(
            title="YouTube test lecture",
            filename="youtube_test",
            file_path="https://youtu.be/abcdefghijk",
            file_size=0,
            mime_type="video/youtube",
            source_url="https://youtu.be/abcdefghijk",
            duration=10,
            status="Uploaded",
            transcript_status="pending",
            frames_status="pending",
            embedding_status="pending",
        )

        def fake_index_transcripts(video_id, db):
            chunk = TranscriptChunk(
                video_id=video_id,
                chunk_index=0,
                start_time=0,
                end_time=10,
                timestamp_formatted="00:00 – 00:10",
                text="A YouTube transcript chunk.",
                embedding=serialize_embedding(
                    [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1),
                    "A YouTube transcript chunk.",
                ),
                embedding_status="ready",
            )
            db.add(chunk)
            db.query(Video).filter(Video.id == video_id).update(
                {"embedding_status": "ready"}
            )
            db.commit()
            return [chunk]

        class ImmediateFuture:
            def __init__(self, value):
                self.value = value

            def result(self):
                return self.value

        def run_resource_task(function, *args, **kwargs):
            return ImmediateFuture(function(*args, **kwargs))

        def fake_download(url, output_template):
            self.assertEqual(url, "https://youtu.be/abcdefghijk")
            downloaded_path = Path(output_template.replace("%(ext)s", "mp4"))
            shutil.copyfile(source_path, downloaded_path)
            return True

        with (
            patch("app.services.video_processor.SessionLocal", self.SessionLocal),
            patch("app.services.video_processor.settings.FRAMES_DIR", str(Path(self.temp_dir.name) / "frames")),
            patch(
                "app.services.video_processor.fetch_youtube_metadata",
                return_value={"title": "YouTube test lecture", "duration": 10},
            ),
            patch(
                "app.services.video_processor.fetch_youtube_captions",
                return_value=[
                    {
                        "segment_id": "#100",
                        "start_time": 0,
                        "end_time": 10,
                        "text": "A YouTube transcript segment.",
                        "source_type": "youtube_captions",
                    }
                ],
            ),
            patch(
                "app.services.video_processor.download_youtube_video",
                side_effect=fake_download,
            ),
            patch(
                "app.services.video_processor.rag_service.index_video_transcripts",
                side_effect=fake_index_transcripts,
            ),
            patch("app.services.video_processor.rag_service.index_video_frames"),
            patch.object(
                self.processor,
                "_submit_resource_task",
                side_effect=run_resource_task,
            ),
        ):
            self.processor._process_video(video.id, frame_interval=5)

        self.session.expire_all()
        saved_frames = (
            self.session.query(VideoFrame)
            .filter(VideoFrame.video_id == video.id)
            .order_by(VideoFrame.frame_index)
            .all()
        )
        self.assertEqual(
            self.session.query(Transcript)
            .filter(Transcript.video_id == video.id)
            .count(),
            1,
        )
        self.assertEqual(
            self.session.query(TranscriptChunk)
            .filter(TranscriptChunk.video_id == video.id)
            .count(),
            1,
        )
        self.assertEqual([frame.timestamp for frame in saved_frames], [0, 5])
        self.assertTrue(all(Path(frame.file_path).is_file() for frame in saved_frames))
        self.assertEqual(video.status, "Completed")


if __name__ == "__main__":
    unittest.main()
