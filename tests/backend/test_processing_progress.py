import asyncio
import io
import tempfile
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from starlette.datastructures import UploadFile

from app.api.endpoints import get_video_status, retry_video_processing, upload_video
from app.services.video_processor import VideoProcessorService


class VideoStatusProgressTests(unittest.TestCase):
    def _get_status(self, video_status, job_status, progress_percent):
        now = datetime.now(timezone.utc)
        video = SimpleNamespace(
            status=video_status,
            transcript_status="ready",
            frames_status="ready",
            ocr_status="ready",
            description_status="ready",
            embedding_status="ready",
            created_at=now,
            error_message=None,
        )
        job = SimpleNamespace(
            status=job_status,
            current_stage="Processing",
            progress_percent=progress_percent,
            started_at=now,
            last_heartbeat_at=now,
            elapsed_seconds=4,
            error_message=None,
        )
        query = Mock()
        query.filter.return_value = query
        query.order_by.return_value = query
        query.count.side_effect = [3, 4, 2]
        query.first.return_value = job
        db = Mock()
        db.query.return_value = query

        with patch("app.api.v1.endpoints.videos.get_user_video_or_404", return_value=video):
            return asyncio.run(
                get_video_status(
                    video_id=7,
                    current_user=SimpleNamespace(id=1),
                    db=db,
                )
            )

    def test_processing_status_returns_progress_and_frame_counts(self):
        status = self._get_status("Processing", "processing", 42)

        self.assertEqual(status["progress_percent"], 42)
        self.assertEqual(status["frames_extracted"], 3)
        self.assertEqual(status["transcripts_extracted"], 4)
        self.assertEqual(status["ocr_frames_extracted"], 2)
        self.assertEqual(status["status"], "processing")
        self.assertEqual(status["transcript_status"], "ready")
        self.assertEqual(status["frames_status"], "ready")
        self.assertEqual(status["frame_interval"], 10)

    def test_completed_status_reports_full_progress(self):
        status = self._get_status("Completed", "completed", 91)

        self.assertEqual(status["progress_percent"], 100)
        self.assertEqual(status["status"], "completed")

    def test_progress_persistence_skips_repeated_percentage_commits(self):
        processor = VideoProcessorService()
        job = SimpleNamespace(progress_percent=0, last_heartbeat_at=None)
        db = Mock()
        db.query.return_value.filter.return_value.order_by.return_value.first.return_value = job

        try:
            monotonic_values = [1000] + [1001] * 100 + [1031, 1032]
            with (
                patch("app.services.video_processor.SessionLocal", return_value=db) as session_factory,
                patch(
                    "app.services.video_processor.time.monotonic",
                    side_effect=monotonic_values,
                ),
            ):
                processor._record_progress(19, 30.1)
                for _ in range(100):
                    processor._record_progress(19, 30.9)
                processor._record_progress(19, 30.9)
                processor._record_progress(19, 31.0)

            self.assertEqual(session_factory.call_count, 3)
            self.assertEqual(db.commit.call_count, 3)
            self.assertEqual(job.progress_percent, 31)
        finally:
            processor.shutdown()

    def test_video_processor_executors_can_restart_after_shutdown(self):
        processor = VideoProcessorService()
        processor.start()
        first_video_executor = processor._executor
        first_resource_executor = processor._task_executor

        processor.shutdown()

        self.assertIsNone(processor._executor)
        self.assertIsNone(processor._task_executor)
        processor.start()
        self.assertIsNot(processor._executor, first_video_executor)
        self.assertIsNot(processor._task_executor, first_resource_executor)
        processor.shutdown()

    def test_upload_starts_processing_with_the_selected_frame_interval(self):
        db = Mock()
        db.refresh.side_effect = lambda video: setattr(video, "id", 12)
        current_user = SimpleNamespace(id=4)
        uploaded_file = UploadFile(
            filename="lecture.mp4",
            file=io.BytesIO(b"video"),
        )

        with tempfile.TemporaryDirectory() as upload_dir:
            with (
                patch("app.api.v1.endpoints.videos.settings.UPLOAD_DIR", upload_dir),
                patch("app.api.v1.endpoints.videos.video_processor.process_video_task") as start_task,
            ):
                video = asyncio.run(
                    upload_video(
                        file=uploaded_file,
                        frame_interval=5,
                        current_user=current_user,
                        db=db,
                    )
                )

        self.assertEqual(video.id, 12)
        self.assertEqual(video.frame_interval, 5)
        start_task.assert_called_once_with(12, frame_interval=5)

    def test_reextracting_frames_does_not_restart_the_transcript_pipeline(self):
        video = SimpleNamespace(
            id=12,
            title="Lecture",
            status="Completed",
            transcript_status="ready",
            frames_status="ready",
            ocr_status="ready",
            description_status="ready",
            embedding_status="ready",
            frame_interval=10,
        )
        db = Mock()
        db.query.return_value.filter.return_value.count.side_effect = [1, 1]
        db.query.return_value.filter.return_value.first.return_value = None
        with (
            patch("app.api.v1.endpoints.videos.get_user_video_or_404", return_value=video),
            patch(
                "app.api.v1.endpoints.videos.video_processor.reextract_video_frames",
                return_value=True,
            ) as reextract,
            patch("app.api.v1.endpoints.videos.video_processor.process_video_task") as start_pipeline,
        ):
            result = asyncio.run(
                retry_video_processing(
                    video_id=12,
                    frame_interval=5,
                    current_user=SimpleNamespace(id=4),
                    db=db,
                )
            )

        reextract.assert_called_once_with(12, 5)
        start_pipeline.assert_not_called()
        self.assertEqual(result["frames_status"], "processing")
        self.assertEqual(result["frame_interval"], 5)

    def test_duplicate_reextract_request_is_idempotent(self):
        video = SimpleNamespace(
            id=12,
            title="Lecture",
            status="Completed",
            transcript_status="ready",
            frames_status="processing",
            ocr_status="processing",
            description_status="processing",
            embedding_status="ready",
            frame_interval=5,
        )
        db = Mock()
        db.query.return_value.filter.return_value.count.side_effect = [1, 1]
        with (
            patch("app.api.v1.endpoints.videos.get_user_video_or_404", return_value=video),
            patch(
                "app.api.v1.endpoints.videos.video_processor.reextract_video_frames",
                return_value=False,
            ) as reextract,
            patch("app.api.v1.endpoints.videos.video_processor.process_video_task") as start_pipeline,
        ):
            result = asyncio.run(
                retry_video_processing(
                    video_id=12,
                    frame_interval=5,
                    current_user=SimpleNamespace(id=4),
                    db=db,
                )
            )

        reextract.assert_called_once_with(12, 5)
        start_pipeline.assert_not_called()
        self.assertTrue(result["already_processing"])
        self.assertEqual(result["frames_status"], "processing")

    def test_completed_video_without_transcript_is_requeued_for_full_processing(self):
        video = SimpleNamespace(
            id=12,
            title="Lecture",
            status="Completed",
            transcript_status="ready",
            transcript_error=None,
            frames_status="ready",
            frames_error=None,
            ocr_status="ready",
            description_status="ready",
            embedding_status="ready",
            embedding_error=None,
            frame_interval=5,
            error_message=None,
        )
        db = Mock()
        db.query.return_value.filter.return_value.count.side_effect = [0, 3]
        with (
            patch("app.api.v1.endpoints.videos.get_user_video_or_404", return_value=video),
            patch("app.api.v1.endpoints.videos.video_processor.process_video_task") as start_pipeline,
            patch("app.api.v1.endpoints.videos.video_processor.reextract_video_frames") as reextract,
        ):
            db.query.return_value.filter.return_value.first.return_value = None
            result = asyncio.run(
                retry_video_processing(
                    video_id=12,
                    frame_interval=5,
                    current_user=SimpleNamespace(id=4),
                    db=db,
                )
            )

        start_pipeline.assert_called_once_with(
            12,
            frame_interval=5,
            retry_failed=True,
        )
        reextract.assert_not_called()
        self.assertEqual(result["status"], "Uploaded")
        self.assertEqual(video.transcript_status, "pending")


if __name__ == "__main__":
    unittest.main()
