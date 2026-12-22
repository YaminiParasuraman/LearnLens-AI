import json
import logging
import os
import shutil
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import List
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.models import (
    Video,
    Transcript,
    TranscriptChunk,
    VideoFrame,
    Quiz,
    ProcessingJob,
)
from app.utils.ffmpeg import (
    FrameExtractionError,
    extract_audio,
    extract_frames,
    get_video_duration,
    format_seconds,
)
from app.services.transcription_service import transcription_service
from app.services.rag_service import rag_service
from app.services.youtube_service import (
    extract_youtube_video_id,
    fetch_youtube_metadata,
    fetch_youtube_captions,
    download_youtube_audio,
    download_youtube_video
)

logger = logging.getLogger(__name__)


def generate_mock_transcripts(video_title: str, duration: float) -> List[dict]:
    """Generates realistic structured lecture transcripts if Cloud API is unconfigured."""
    transcripts = []
    step = 30.0
    current_time = 0.0
    seg_idx = 100

    sample_topics = [
        f"Welcome to this session on {video_title}. Today we will cover key principles and practical implementations.",
        "Let us examine the architecture and main structural components demonstrated in this section.",
        "Here we can observe how information flows between the layers and produces the expected outputs.",
        "Notice the specific parameters and configurations highlighted in the lecture slide.",
        "To summarize this segment, remember to focus on efficiency, latency, and model accuracy."
    ]

    while current_time < duration:
        end_time = min(current_time + step, duration)
        topic_text = sample_topics[(seg_idx - 100) % len(sample_topics)]
        transcripts.append({
            "segment_id": f"#{seg_idx}",
            "start_time": current_time,
            "end_time": end_time,
            "text": f"[{format_seconds(current_time)}] {topic_text}"
        })
        current_time += step
        seg_idx += 1

    return transcripts


class VideoProcessorService:
    """
    Synchronous Sequential Video Processor using threading.Lock:
    - Enforces single-concurrency (Requirement 9).
    - Works correctly with Starlette BackgroundTasks which runs sync
      functions in a thread pool.
    - Extracts audio via FFmpeg to temporary file (Requirement 4 & 11).
    - Extracts frames at the requested interval, scaled for clear OCR and display.
    - Records frame timestamps and metadata in SQLite (Requirement 7).
    - Updates status: Uploaded -> Processing -> Completed / Failed (Requirement 8).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._queue_lock = threading.Lock()
        self._progress_lock = threading.Lock()
        self._executor_lock = threading.Lock()
        self._active_videos = set()
        self._active_frame_videos = set()
        self._last_recorded_progress = {}
        self._last_progress_heartbeat = {}
        self._executor = None
        self._task_executor = None

    def start(self):
        with self._executor_lock:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(
                    max_workers=1,
                    thread_name_prefix="video_worker",
                )
            if self._task_executor is None:
                self._task_executor = ThreadPoolExecutor(
                    max_workers=2,
                    thread_name_prefix="video_resource_worker",
                )

    def shutdown(self):
        with self._executor_lock:
            video_executor = self._executor
            resource_executor = self._task_executor

        # Drain video tasks first because they may still submit frame/OCR work.
        if video_executor is not None:
            video_executor.shutdown(wait=True)
        if resource_executor is not None:
            resource_executor.shutdown(wait=True)
        with self._executor_lock:
            if self._executor is video_executor:
                self._executor = None
            if self._task_executor is resource_executor:
                self._task_executor = None

    def _submit_video_task(self, function, *args, **kwargs):
        self.start()
        with self._executor_lock:
            executor = self._executor
        return executor.submit(function, *args, **kwargs)

    def _submit_resource_task(self, function, *args, **kwargs):
        self.start()
        with self._executor_lock:
            executor = self._task_executor
        return executor.submit(function, *args, **kwargs)

    def recover_interrupted_jobs(self) -> int:
        """Recover videos/jobs left in Uploaded/Processing/queued state after an unexpected restart."""
        db = SessionLocal()
        recovered_video_ids = []
        try:
            interrupted_jobs = (
                db.query(ProcessingJob)
                .filter(ProcessingJob.status.in_(["queued", "processing", "retry_scheduled"]))
                .all()
            )
            for job in interrupted_jobs:
                job.status = "retry_scheduled"
                job.current_stage = "Recovering interrupted job after restart"
                if job.video_id not in recovered_video_ids:
                    recovered_video_ids.append(job.video_id)

            interrupted_videos = (
                db.query(Video)
                .filter(Video.status.in_(["Uploaded", "Processing"]))
                .all()
            )
            for video in interrupted_videos:
                video.status = "Uploaded"
                if video.id not in recovered_video_ids:
                    recovered_video_ids.append(video.id)

            if interrupted_jobs or interrupted_videos:
                db.commit()
        except Exception as exc:
            logger.warning("Job recovery scan failed: %s", exc)
            db.rollback()
            return 0
        finally:
            db.close()

        for vid in recovered_video_ids:
            try:
                self.process_video_task(vid)
            except Exception as exc:
                logger.warning("Failed to re-queue interrupted video %s: %s", vid, exc)
        if recovered_video_ids:
            logger.info("Recovered %d interrupted video job(s) on startup.", len(recovered_video_ids))
        return len(recovered_video_ids)
        return executor.submit(function, *args, **kwargs)

    def _run_with_lock(
        self,
        video_id: int,
        frame_interval: int = 10,
        retry_failed: bool = False,
    ):
        try:
            with self._lock:
                self._process_video(
                    video_id,
                    frame_interval=frame_interval,
                    retry_failed=retry_failed,
                )
        finally:
            with self._queue_lock:
                self._active_videos.discard(video_id)
            self._clear_recorded_progress(video_id)

    def _clear_recorded_progress(self, video_id: int):
        with self._progress_lock:
            self._last_recorded_progress.pop(video_id, None)
            self._last_progress_heartbeat.pop(video_id, None)

    def _upsert_job(self, db, video_id: int, user_id: int = None, create_new: bool = False, **fields):
        """Create or update the active ProcessingJob record with a fresh heartbeat."""
        job = None
        if not create_new:
            job = (
                db.query(ProcessingJob)
                .filter(ProcessingJob.video_id == video_id)
                .order_by(ProcessingJob.id.desc())
                .first()
            )
        if job is None:
            job = ProcessingJob(video_id=video_id, user_id=user_id)
            db.add(job)
        for k, v in fields.items():
            if k == "progress_percent":
                v = max(int(job.progress_percent or 0), min(100, max(0, int(v))))
            setattr(job, k, v)
        job.last_heartbeat_at = datetime.utcnow()
        db.commit()
        with self._progress_lock:
            if "progress_percent" in fields:
                self._last_recorded_progress[video_id] = max(
                    self._last_recorded_progress.get(video_id, -1),
                    int(job.progress_percent or 0),
                )
            self._last_progress_heartbeat[video_id] = time.monotonic()
        return job

    def _record_progress(self, video_id: int, progress_percent: float):
        updated_progress = min(99, max(0, int(progress_percent)))
        now = time.monotonic()
        with self._progress_lock:
            last_progress = self._last_recorded_progress.get(video_id, -1)
            last_heartbeat = self._last_progress_heartbeat.get(video_id, 0)
            if (
                updated_progress <= last_progress
                and now - last_heartbeat < 30
            ):
                return

            db = SessionLocal()
            try:
                job = (
                    db.query(ProcessingJob)
                    .filter(ProcessingJob.video_id == video_id)
                    .order_by(ProcessingJob.id.desc())
                    .first()
                )
                if not job:
                    return

                persisted_progress = int(job.progress_percent or 0)
                if (
                    updated_progress <= persisted_progress
                    and now - last_heartbeat < 30
                ):
                    self._last_recorded_progress[video_id] = max(
                        last_progress,
                        persisted_progress,
                    )
                    return

                job.progress_percent = max(persisted_progress, updated_progress)
                job.last_heartbeat_at = datetime.utcnow()
                db.commit()
                self._last_recorded_progress[video_id] = max(
                    last_progress,
                    int(job.progress_percent or 0),
                )
                self._last_progress_heartbeat[video_id] = now
            except Exception as progress_error:
                db.rollback()
                logger.warning(
                    "Could not update processing progress for video %s: %s",
                    video_id,
                    progress_error,
                )
            finally:
                db.close()

    def _set_resource_status(
        self,
        video_id: int,
        resource: str,
        status: str,
        error: str = None,
    ):
        if resource not in (
            "transcript",
            "frames",
            "ocr",
            "description",
            "embedding",
        ):
            raise ValueError(f"Unknown video resource status: {resource}")
        db = SessionLocal()
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video:
                return
            setattr(video, f"{resource}_status", status)
            setattr(video, f"{resource}_error", error)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception(
                "Could not update %s status for video %s",
                resource,
                video_id,
            )
        finally:
            db.close()

    def _persist_extracted_frames(
        self,
        video_id: int,
        frames_meta,
        db,
        replace_existing: bool = True,
        mark_ready: bool = True,
    ) -> bool:
        video = db.query(Video).filter(Video.id == video_id).first()
        if not video:
            return False
        existing = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .all()
        )
        by_index = {frame.frame_index: frame for frame in existing}
        current_indices = set()
        for data in frames_meta:
            index = int(data["frame_index"])
            frame_path = Path(data["file_path"])
            if not frame_path.is_file() or frame_path.stat().st_size == 0:
                raise RuntimeError(
                    f"Validated frame image is missing or empty: {frame_path}"
                )
            current_indices.add(index)
            frame = by_index.get(index)
            is_new = frame is None
            if frame is None:
                frame = VideoFrame(video_id=video_id, frame_index=index)
                db.add(frame)
            timestamp = float(data["timestamp"])
            content_changed = (
                not is_new and abs(float(frame.timestamp) - timestamp) > 0.001
            )
            frame.timestamp = timestamp
            frame.timestamp_formatted = data["timestamp_formatted"]
            frame.filename = data["filename"]
            stored_frame_path = data["file_path"]
            from app.services.supabase_storage import supabase_storage
            if supabase_storage.is_configured and Path(stored_frame_path).is_file():
                frame_key = f"frames/{video_id}/{data['filename']}"
                supabase_storage.upload_file(stored_frame_path, frame_key, content_type="image/jpeg")
                stored_frame_path = frame_key
            frame.file_path = stored_frame_path
            if is_new or replace_existing or content_changed:
                frame.ocr_text = None
                frame.visual_description = None
                frame.embedding = None
                frame.ocr_status = "pending"
                frame.ocr_error = None
                frame.description_status = "pending"
                frame.description_error = None
                frame.embedding_status = "pending"
                frame.embedding_error = None
        if replace_existing:
            for frame in existing:
                if frame.frame_index not in current_indices:
                    db.delete(frame)
        db.commit()
        if mark_ready:
            self._set_resource_status(video_id, "frames", "ready")
        return True

    def _persist_partial_frames(self, video_id: int, frames_meta):
        if not frames_meta:
            return
        db = SessionLocal()
        try:
            self._persist_extracted_frames(
                video_id,
                frames_meta,
                db,
                replace_existing=False,
                mark_ready=False,
            )
        finally:
            db.close()

    def _process_youtube_frames(
        self,
        video_id: int,
        frame_interval: int,
        retry_failed: bool = False,
    ):
        db = SessionLocal()
        yt_temp_dir = None
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video:
                return
            source_url = video.source_url or video.file_path
            duration = video.duration
            user_id_folder = str(video.owner_user_id) if video.owner_user_id else "global"
            frames_dir = settings.frames_path / user_id_folder / str(video_id)
            frames_dir.mkdir(parents=True, exist_ok=True)
            db.expunge(video)
            db.close()
            db = None

            yt_temp_dir = tempfile.mkdtemp(prefix=f"rag_yt_frames_{video_id}_")
            yt_video_template = os.path.join(yt_temp_dir, "video.%(ext)s")
            if not download_youtube_video(source_url, yt_video_template):
                raise RuntimeError("Unable to download a video stream for frame extraction.")
            candidate_videos = list(Path(yt_temp_dir).glob("video.*"))
            if not candidate_videos:
                raise RuntimeError("Video download completed without creating a video file.")

            frames_meta = extract_frames(
                video_path=candidate_videos[0],
                output_dir=frames_dir,
                interval_seconds=max(1, int(frame_interval)),
                max_width=settings.FRAME_MAX_WIDTH,
                duration_seconds=duration,
                progress_callback=lambda progress: self._record_progress(
                    video_id,
                    15 + 65 * progress,
                ),
            )
            if not frames_meta:
                raise RuntimeError("Frame extraction completed without producing any frames.")

            db = SessionLocal()
            if not self._persist_extracted_frames(video_id, frames_meta, db):
                return

            try:
                rag_service.index_video_frames(
                    video_id,
                    db,
                    retry_failed=retry_failed,
                )
            except Exception as indexing_error:
                db.rollback()
                logger.warning(
                    "Failed to auto-index visual frames for YouTube video %s: %s",
                    video_id,
                    indexing_error,
                )
            logger.info(
                "Extracted %s frames for YouTube video %s at %s-second intervals.",
                len(frames_meta),
                video_id,
                frame_interval,
            )
        except FrameExtractionError as frame_error:
            if db is not None:
                db.rollback()
            try:
                self._persist_partial_frames(video_id, frame_error.frames_metadata)
            except Exception as persistence_error:
                logger.exception(
                    "Could not persist valid partial frames for YouTube video %s",
                    video_id,
                )
                frame_error = FrameExtractionError(
                    f"{frame_error}; partial-frame persistence failed: {persistence_error}",
                    frames_metadata=frame_error.frames_metadata,
                    return_code=frame_error.return_code,
                    timed_out=frame_error.timed_out,
                )
            self._set_resource_status(
                video_id,
                "frames",
                "failed",
                str(frame_error),
            )
            logger.error(
                "Frame extraction failed for YouTube video %s: %s",
                video_id,
                frame_error,
                exc_info=True,
            )
        except Exception as frame_error:
            if db is not None:
                db.rollback()
            self._set_resource_status(
                video_id,
                "frames",
                "failed",
                str(frame_error),
            )
            logger.exception(
                "Frame extraction failed for YouTube video %s",
                video_id,
            )
        finally:
            if db is not None:
                db.close()
            if yt_temp_dir:
                shutil.rmtree(yt_temp_dir, ignore_errors=True)

    def _process_local_frames(
        self,
        video_id: int,
        video_path: Path,
        duration: float,
        frame_interval: int,
        retry_failed: bool = False,
    ):
        db = SessionLocal()
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video:
                return
            user_id_folder = str(video.owner_user_id) if video.owner_user_id else "global"
            frames_dir = settings.frames_path / user_id_folder / str(video_id)
            frames_dir.mkdir(parents=True, exist_ok=True)
            db.close()
            db = None

            frames_meta = extract_frames(
                video_path=video_path,
                output_dir=frames_dir,
                interval_seconds=max(1, int(frame_interval)),
                max_width=settings.FRAME_MAX_WIDTH,
                duration_seconds=duration,
                progress_callback=lambda progress: self._record_progress(
                    video_id,
                    5 + 65 * progress,
                ),
            )
            if not frames_meta:
                raise RuntimeError("Frame extraction completed without producing any frames.")

            db = SessionLocal()
            if not self._persist_extracted_frames(video_id, frames_meta, db):
                return

            try:
                rag_service.index_video_frames(
                    video_id,
                    db,
                    retry_failed=retry_failed,
                )
            except Exception as indexing_error:
                db.rollback()
                logger.warning(
                    "Failed to auto-index visual frames for video %s: %s",
                    video_id,
                    indexing_error,
                )
            logger.info(
                "Extracted %s frames for video %s at %s-second intervals.",
                len(frames_meta),
                video_id,
                frame_interval,
            )
        except FrameExtractionError as frame_error:
            if db is not None:
                db.rollback()
            try:
                self._persist_partial_frames(video_id, frame_error.frames_metadata)
            except Exception as persistence_error:
                logger.exception(
                    "Could not persist valid partial frames for video %s",
                    video_id,
                )
                frame_error = FrameExtractionError(
                    f"{frame_error}; partial-frame persistence failed: {persistence_error}",
                    frames_metadata=frame_error.frames_metadata,
                    return_code=frame_error.return_code,
                    timed_out=frame_error.timed_out,
                )
            self._set_resource_status(
                video_id,
                "frames",
                "failed",
                str(frame_error),
            )
            logger.error(
                "Frame extraction failed for video %s: %s",
                video_id,
                frame_error,
                exc_info=True,
            )
        except Exception as frame_error:
            if db is not None:
                db.rollback()
            self._set_resource_status(
                video_id,
                "frames",
                "failed",
                str(frame_error),
            )
            logger.exception("Frame extraction failed for video %s", video_id)
        finally:
            if db is not None:
                db.close()

    def process_video_task(
        self,
        video_id: int,
        frame_interval: int = 10,
        retry_failed: bool = False,
    ):
        """
        Queue one processing run per video and return immediately.
        """
        with self._queue_lock:
            if (
                video_id in self._active_videos
                or video_id in self._active_frame_videos
            ):
                logger.info(f"Video {video_id} is already queued or processing; skipping duplicate job.")
                return
            self._active_videos.add(video_id)
        db = SessionLocal()
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video:
                logger.warning("Cannot process missing video %s.", video_id)
                with self._queue_lock:
                    self._active_videos.discard(video_id)
                return

            existing_job = (
                db.query(ProcessingJob)
                .filter(ProcessingJob.video_id == video_id)
                .order_by(ProcessingJob.id.desc())
                .first()
            )
            has_recent_heartbeat = (
                existing_job
                and existing_job.last_heartbeat_at
                and datetime.utcnow() - existing_job.last_heartbeat_at < timedelta(minutes=3)
            )
            if (
                existing_job
                and existing_job.status in ("queued", "processing")
                and has_recent_heartbeat
            ):
                logger.info(
                    "Video %s already has an active processing job; skipping duplicate.",
                    video_id,
                )
                with self._queue_lock:
                    self._active_videos.discard(video_id)
                return

            transcripts_exist = (
                db.query(Transcript.id)
                .filter(Transcript.video_id == video_id)
                .first()
                is not None
            )
            transcript_chunks_exist = (
                db.query(TranscriptChunk.id)
                .filter(TranscriptChunk.video_id == video_id)
                .first()
                is not None
            )
            frames_exist = (
                db.query(VideoFrame.id)
                .filter(VideoFrame.video_id == video_id)
                .first()
                is not None
            )
            if (
                video.status == "Completed"
                and video.transcript_status == "ready"
                and video.embedding_status == "ready"
                and video.frames_status == "ready"
                and transcripts_exist
                and transcript_chunks_exist
                and frames_exist
                and int(video.frame_interval or 10) == int(frame_interval)
            ):
                logger.info(
                    "Video %s and its resources are already ready; skipping duplicate.",
                    video_id,
                )
                with self._queue_lock:
                    self._active_videos.discard(video_id)
                return
            if not transcripts_exist:
                video.transcript_status = "processing"
                video.transcript_error = None
            if not (
                video.embedding_status == "ready"
                and transcript_chunks_exist
            ):
                video.embedding_status = "processing"
                video.embedding_error = None
            if not (
                video.frames_status == "ready"
                and frames_exist
                and int(video.frame_interval or 10) == int(frame_interval)
            ):
                video.frames_status = "processing"
                video.frames_error = None
                video.frame_interval = max(1, min(120, int(frame_interval)))
            db.commit()
            self._upsert_job(
                db,
                video_id,
                user_id=video.owner_user_id,
                create_new=True,
                status="queued",
                current_stage="Queued for processing",
                started_at=None,
                ended_at=None,
                elapsed_seconds=0,
                progress_percent=0,
                error_message=None,
            )
        except Exception:
            db.rollback()
            with self._queue_lock:
                self._active_videos.discard(video_id)
            logger.exception("Could not queue processing for video %s.", video_id)
            raise
        finally:
            db.close()
        self._submit_video_task(
            self._run_with_lock,
            video_id,
            frame_interval,
            retry_failed,
        )

    def reextract_video_frames(self, video_id: int, frame_interval: int) -> bool:
        interval = max(1, min(120, int(frame_interval)))
        with self._queue_lock:
            if (
                video_id in self._active_videos
                or video_id in self._active_frame_videos
            ):
                return False
            self._active_frame_videos.add(video_id)

        db = SessionLocal()
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video or video.status != "Completed":
                raise ValueError("Frames can only be re-extracted after the video is ready.")
            if video.frames_status == "processing":
                with self._queue_lock:
                    self._active_frame_videos.discard(video_id)
                return False

            is_youtube = (
                video.mime_type == "video/youtube"
                or bool(video.source_url and (
                    "youtube.com" in video.source_url
                    or "youtu.be" in video.source_url
                ))
            )
            video_path = video.file_path
            duration = video.duration or 60.0
            video.frame_interval = interval
            video.frames_status = "processing"
            video.frames_error = None
            db.commit()
        except Exception:
            db.rollback()
            with self._queue_lock:
                self._active_frame_videos.discard(video_id)
            raise
        finally:
            db.close()

        try:
            self._submit_resource_task(
                self._run_frame_reextract,
                video_id,
                interval,
                is_youtube,
                video_path,
                duration,
            )
        except Exception:
            self._set_resource_status(
                video_id,
                "frames",
                "failed",
                "Unable to start frame extraction.",
            )
            with self._queue_lock:
                self._active_frame_videos.discard(video_id)
            logger.exception("Could not start frame re-extraction for video %s", video_id)
            raise
        return True

    def _run_frame_reextract(
        self,
        video_id: int,
        frame_interval: int,
        is_youtube: bool,
        video_path: str,
        duration: float,
    ):
        try:
            if is_youtube:
                self._process_youtube_frames(
                    video_id,
                    frame_interval,
                    retry_failed=True,
                )
            else:
                self._process_local_frames(
                    video_id,
                    Path(video_path),
                    duration,
                    frame_interval,
                    retry_failed=True,
                )
        finally:
            with self._queue_lock:
                self._active_frame_videos.discard(video_id)
            self._clear_recorded_progress(video_id)

    def _finalize_processing_job(self, db, video_id: int, elapsed_seconds: int):
        video = db.query(Video).filter(Video.id == video_id).first()
        if not video:
            raise RuntimeError(f"Video {video_id} was removed before processing finished.")
        db.refresh(video)

        transcript_count = (
            db.query(Transcript)
            .filter(Transcript.video_id == video_id)
            .count()
        )
        frame_count = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .count()
        )
        failures = []

        if transcript_count == 0 or video.transcript_status != "ready":
            transcript_error = video.transcript_error
            if transcript_count == 0:
                transcript_error = transcript_error or "No transcript segments were saved."
            elif video.transcript_status != "failed":
                transcript_error = transcript_error or "Transcript processing did not reach ready state."
            video.transcript_status = "failed"
            video.transcript_error = transcript_error
            failures.append(f"Transcript: {transcript_error}")

        chunk_count = (
            db.query(TranscriptChunk)
            .filter(TranscriptChunk.video_id == video_id)
            .count()
        )
        if chunk_count == 0 or video.embedding_status != "ready":
            embedding_error = video.embedding_error
            if chunk_count == 0:
                embedding_error = embedding_error or "No transcript embeddings were saved."
            elif video.embedding_status != "failed":
                embedding_error = embedding_error or "Transcript embedding did not reach ready state."
            video.embedding_status = "failed"
            video.embedding_error = embedding_error
            failures.append(f"Transcript embeddings: {embedding_error}")

        if frame_count == 0 or video.frames_status != "ready":
            frames_error = video.frames_error
            if frame_count == 0:
                frames_error = frames_error or "No video frames were saved."
            elif video.frames_status != "failed":
                frames_error = frames_error or "Frame processing did not reach ready state."
            video.frames_status = "failed"
            video.frames_error = frames_error
            failures.append(f"Frames: {frames_error}")

        if failures:
            error_message = "Required video resources are incomplete. " + " ".join(failures)
            video.status = "Failed"
            video.error_message = error_message
            db.commit()
            self._upsert_job(
                db,
                video_id,
                status="failed",
                ended_at=datetime.utcnow(),
                elapsed_seconds=elapsed_seconds,
                current_stage="Required transcript/frame processing failed",
                error_message=error_message,
            )
            logger.error(
                "Video %s was not marked completed: %s transcripts and %s frames saved. %s",
                video_id,
                transcript_count,
                frame_count,
                error_message,
            )
            return False, transcript_count, frame_count

        video.status = "Completed"
        video.error_message = None
        db.commit()
        self._upsert_job(
            db,
            video_id,
            status="completed",
            ended_at=datetime.utcnow(),
            elapsed_seconds=elapsed_seconds,
            progress_percent=100,
            current_stage="Processing completed",
            error_message=None,
        )
        return True, transcript_count, frame_count

    def _process_video(
        self,
        video_id: int,
        frame_interval: int = 10,
        retry_failed: bool = False,
    ):
        import time as _time
        t_total_start = _time.perf_counter()
        db = SessionLocal()
        temp_dir = None
        video_ready = False
        youtube_frames_future = None
        local_frames_future = None
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video:
                logger.warning(f"Video {video_id} not found for processing.")
                return
            frame_interval = max(
                1,
                min(120, int(video.frame_interval or frame_interval)),
            )
            existing_frame_records = (
                db.query(VideoFrame)
                .filter(VideoFrame.video_id == video_id)
                .order_by(VideoFrame.frame_index.asc())
                .all()
            )
            reuse_frames = (
                video.frames_status == "ready"
                and bool(existing_frame_records)
                and all(Path(frame.file_path).is_file() for frame in existing_frame_records)
            )
            existing_transcripts = (
                db.query(Transcript)
                .filter(Transcript.video_id == video_id)
                .order_by(Transcript.start_time.asc())
                .all()
            )
            sample_transcript = " ".join(
                transcript.text or "" for transcript in existing_transcripts[:3]
            )
            mock_patterns = (
                "Welcome to this session on",
                "Let us examine the architecture",
                "Here we can observe how information flows",
                "Notice the specific parameters",
                "To summarize this segment",
            )
            reuse_transcripts = bool(existing_transcripts) and not any(
                pattern in sample_transcript for pattern in mock_patterns
            )

            video.status = "Processing"
            video.error_message = None
            if reuse_transcripts:
                video.transcript_status = "ready"
                video.transcript_error = None
            else:
                video.transcript_status = "processing"
                video.transcript_error = None
            video.embedding_status = "processing"
            video.embedding_error = None
            if reuse_frames:
                video.frames_status = "ready"
                video.frames_error = None
            db.commit()
            self._upsert_job(
                db,
                video_id,
                user_id=video.owner_user_id,
                status="processing",
                started_at=datetime.utcnow(),
                ended_at=None,
                elapsed_seconds=0,
                progress_percent=2,
                current_stage="Extracting audio",
                error_message=None,
            )

            # ─── CASE A: YouTube Video Processing ────────────────────────────
            is_youtube = (video.mime_type == "video/youtube") or bool(video.source_url and ("youtube.com" in video.source_url or "youtu.be" in video.source_url))

            if is_youtube:
                logger.info(f"Processing YouTube video {video_id}: {video.source_url or video.file_path}")
                yt_id = extract_youtube_video_id(video.source_url or video.file_path)
                if not yt_id:
                    raise ValueError("Could not extract a valid 11-character YouTube video ID from the provided URL.")

                video_ready = True

                # 1. Fetch public metadata (title, duration)
                try:
                    meta = fetch_youtube_metadata(video.source_url or video.file_path)
                    if meta.get("title") and (video.title.startswith("YouTube Lecture") or not video.title):
                        video.title = meta["title"]
                    if meta.get("duration") and meta["duration"] > 0:
                        video.duration = meta["duration"]
                    db.commit()
                except Exception as meta_err:
                    db.rollback()
                    logger.warning(f"Failed to fetch YouTube metadata for {video_id}: {meta_err}")
                if not reuse_frames:
                    youtube_frames_future = self._submit_resource_task(
                        self._process_youtube_frames,
                        video_id,
                        frame_interval,
                        retry_failed,
                    )

                # 2. Extract Captions / Transcripts
                self._upsert_job(
                    db,
                    video_id,
                    current_stage="Generating transcript",
                    progress_percent=5,
                )
                segments = None
                if reuse_transcripts:
                    segments = [
                        {
                            "segment_id": transcript.segment_id,
                            "start_time": transcript.start_time,
                            "end_time": transcript.end_time,
                            "text": transcript.text,
                            "source_type": transcript.source_type or "youtube_captions",
                        }
                        for transcript in existing_transcripts
                    ]
                else:
                    try:
                        segments = fetch_youtube_captions(yt_id)
                    except Exception as cap_err:
                        logger.warning(f"YouTube captions extraction failed for {yt_id}: {cap_err}")

                # 3. Fallback: Download audio only if captions unavailable
                if not segments:
                    logger.info(f"Captions not available for YouTube video {yt_id}. Attempting legal audio fallback...")
                    temp_dir = tempfile.mkdtemp(prefix=f"rag_yt_audio_{video_id}_")
                    temp_audio_template = os.path.join(temp_dir, "audio.%(ext)s")
                    download_ok = download_youtube_audio(video.source_url or video.file_path, temp_audio_template)
                    
                    # Find converted WAV or audio file
                    candidate_wavs = list(Path(temp_dir).glob("*.wav")) or list(Path(temp_dir).glob("audio.*"))
                    if candidate_wavs and candidate_wavs[0].exists():
                        target_audio = candidate_wavs[0]
                        stt_segments = transcription_service.transcribe_audio(
                            audio_path=target_audio,
                            video_title=video.title,
                            duration=video.duration or 60.0,
                            progress_callback=lambda progress: self._record_progress(
                                video_id, 5 + 10 * progress
                            ),
                        )
                        if stt_segments:
                            for s in stt_segments:
                                s["source_type"] = "youtube_audio"
                            segments = stt_segments

                if not segments:
                    raise ValueError(
                        "No accessible captions or audio transcript could be extracted for this YouTube video. "
                        "The video may have subtitles disabled, or is restricted."
                    )

                # Clear old transcripts and save new segments
                if not reuse_transcripts:
                    db.query(Transcript).filter(Transcript.video_id == video_id).delete()
                    for seg in segments:
                        transcript_rec = Transcript(
                            video_id=video_id,
                            segment_id=seg.get("segment_id", f"#{int(seg['start_time'])}"),
                            start_time=float(seg["start_time"]),
                            end_time=float(seg["end_time"]),
                            text=seg["text"],
                            source_type=seg.get("source_type", "youtube_captions")
                        )
                        db.add(transcript_rec)
                db.flush()  # Use flush to keep session alive for subsequent operations
                logger.info(f"Saved {len(segments)} YouTube transcript segments for video {video_id}")
                video.transcript_status = "ready"
                video.transcript_error = None
                video.embedding_status = "processing"
                video.embedding_error = None
                db.commit()

                # YouTube frame work is performed by the separate background task.
                # Index the transcript before marking it ready for AI questions.
                self._upsert_job(
                    db,
                    video_id,
                    current_stage="Creating embeddings",
                    progress_percent=90,
                )
                try:
                    chunks = rag_service.index_video_transcripts(video_id, db)
                    if not chunks:
                        raise ValueError(
                            "Transcript was generated but could not be indexed for AI questions."
                        )
                except Exception as rag_err:
                    db.rollback()
                    self._set_resource_status(
                        video_id,
                        "embedding",
                        "failed",
                        str(rag_err),
                    )
                    logger.exception(
                        "Failed to auto-index transcript chunks for YouTube video %s",
                        video_id,
                    )

                if youtube_frames_future:
                    youtube_frames_future.result()
                elif reuse_frames:
                    try:
                        rag_service.index_video_frames(
                            video_id,
                            db,
                            retry_failed=retry_failed,
                        )
                    except Exception as frame_index_error:
                        logger.warning(
                            "Could not resume frame resources for video %s: %s",
                            video_id,
                            frame_index_error,
                        )
                total_elapsed = int(_time.perf_counter() - t_total_start)
                completed, transcript_count, frames_count = self._finalize_processing_job(
                    db,
                    video_id,
                    total_elapsed,
                )
                if completed:
                    logger.info(
                        "Successfully processed YouTube video %s: %s transcript segments and %s frames.",
                        video_id,
                        transcript_count,
                        frames_count,
                    )
                return

            # ─── CASE B: Local or Supabase Uploaded Video File Processing ──────
            from contextlib import ExitStack
            from app.services.supabase_storage import supabase_storage

            _temp_stack = ExitStack()
            video_path = Path(video.file_path)
            if not video_path.is_file() and supabase_storage.is_configured:
                video_path = _temp_stack.enter_context(
                    supabase_storage.temporary_local_file(
                        video.file_path,
                        suffix=video_path.suffix or ".mp4",
                    )
                )
            if not video_path.is_file() or video_path.stat().st_size == 0:
                _temp_stack.close()
                raise FileNotFoundError(f"Source video file not found at {video_path}")

            video_ready = True

            # 1. Probe duration in the background after the player becomes available.
            if not video.duration or video.duration <= 0:
                try:
                    video.duration = get_video_duration(video_path)
                    db.commit()
                except Exception as duration_error:
                    db.rollback()
                    logger.warning(
                        "Could not read duration for video %s: %s",
                        video_id,
                        duration_error,
                    )

            # Start frame work independently so its completion cannot delay transcript status.
            temp_dir = tempfile.mkdtemp(prefix=f"rag_video_{video_id}_")
            temp_audio_path = Path(temp_dir) / "extracted_audio.wav"
            interval = max(1, int(frame_interval))
            video_duration = video.duration or 60.0
            if not reuse_frames:
                local_frames_future = self._submit_resource_task(
                    self._process_local_frames,
                    video_id,
                    video_path,
                    video_duration,
                    interval,
                    retry_failed,
                )

            has_real_transcripts = reuse_transcripts
            if existing_transcripts and not has_real_transcripts:
                db.query(Transcript).filter(Transcript.video_id == video_id).delete()
                db.flush()

            video_title = video.title
            self._upsert_job(
                db,
                video_id,
                current_stage="Generating transcript",
                progress_percent=5,
            )
            segments = []
            if not has_real_transcripts:
                try:
                    extract_audio(video_path, temp_audio_path)
                    logger.info("Audio extracted for video %s", video_id)
                    segments = transcription_service.transcribe_audio(
                        audio_path=temp_audio_path,
                        video_title=video_title,
                        duration=video_duration,
                        progress_callback=lambda progress: self._record_progress(
                            video_id,
                            5 + 70 * progress,
                        ),
                    )
                except Exception as transcription_error:
                    self._set_resource_status(
                        video_id,
                        "transcript",
                        "failed",
                        str(transcription_error),
                    )
                    logger.exception(
                        "Transcript generation failed for video %s",
                        video_id,
                    )

            # 5. Persist transcript segments on main DB session
            if not has_real_transcripts and segments:
                for seg in segments:
                    transcript_rec = Transcript(
                        video_id=video_id,
                        segment_id=seg.get("segment_id", f"#{int(seg['start_time'])}"),
                        start_time=float(seg["start_time"]),
                        end_time=float(seg["end_time"]),
                        text=seg["text"],
                        source_type="upload"
                    )
                    db.add(transcript_rec)
                logger.info(f"Saved {len(segments)} transcript segments for video {video_id}")

            # 6. Index transcripts into RAG vector chunks in SQLite (Requirements 2-5)
            if db.query(Transcript.id).filter(Transcript.video_id == video_id).first():
                video.transcript_status = "ready"
                video.transcript_error = None
            else:
                video.transcript_status = "failed"
                video.transcript_error = "No transcript segments were saved."
            video.embedding_status = "processing"
            video.embedding_error = None
            db.commit()
            self._upsert_job(
                db,
                video_id,
                current_stage="Creating embeddings",
                progress_percent=88,
            )
            try:
                transcript_chunks = rag_service.index_video_transcripts(video_id, db)
                if not transcript_chunks:
                    raise ValueError(
                        "No transcript data is available to index for AI questions."
                    )
            except Exception as rag_err:
                db.rollback()
                self._set_resource_status(
                    video_id,
                    "embedding",
                    "failed",
                    str(rag_err),
                )
                logger.exception("Failed to index transcript for video %s", video_id)

            # Notes and quiz are optional study aids, not required for video completion.
            try:
                if db.query(Quiz).filter(Quiz.video_id == video_id).count() == 0:
                    db.add(Quiz(
                        video_id=video_id,
                        question=f"What is the primary topic discussed in {video.title}?",
                        options=json.dumps([
                            {"id": "A", "text": "Operating system architecture"},
                            {"id": "B", "text": f"Foundations of {video.title}"},
                            {"id": "C", "text": "Relational database indexing"},
                        ]),
                        correct_answer="B",
                        explanation=f"The lecture specifically introduces and analyzes {video.title}.",
                    ))
                db.commit()
            except Exception:
                db.rollback()
                logger.exception(
                    "Could not generate initial notes or quiz for video %s",
                    video_id,
                )

            if local_frames_future is not None:
                local_frames_future.result()
            elif reuse_frames:
                try:
                    self._upsert_job(
                        db,
                        video_id,
                        current_stage="Resuming OCR and frame indexing",
                        progress_percent=94,
                    )
                    rag_service.index_video_frames(
                        video_id,
                        db,
                        retry_failed=retry_failed,
                    )
                except Exception as frame_index_error:
                    logger.warning(
                        "Could not resume frame resources for video %s: %s",
                        video_id,
                        frame_index_error,
                    )

            total_elapsed = _time.perf_counter() - t_total_start
            completed, transcript_count, frames_count = self._finalize_processing_job(
                db,
                video_id,
                int(total_elapsed),
            )
            if completed:
                logger.info(
                    "Successfully processed video %s: %s transcript segments and %s frames. Total processing: %.2fs",
                    video_id,
                    transcript_count,
                    frames_count,
                    total_elapsed,
                )

        except Exception as e:
            db.rollback()
            if youtube_frames_future is not None:
                try:
                    youtube_frames_future.result()
                except Exception:
                    logger.exception(
                        "Background YouTube frame task failed for video %s",
                        video_id,
                    )
            if local_frames_future is not None:
                try:
                    local_frames_future.result()
                except Exception:
                    logger.exception(
                        "Background local frame task failed for video %s",
                        video_id,
                    )
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video:
                logger.info(
                    "Stopping processing error handling because video %s was removed.",
                    video_id,
                )
                return
            video.status = "Failed"
            video.error_message = str(e)
            if not video_ready:
                video.transcript_status = "failed"
                video.transcript_error = str(e)
                video.frames_status = "failed"
                video.frames_error = str(e)
            else:
                if video.transcript_status in ("pending", "processing"):
                    video.transcript_status = "failed"
                    video.transcript_error = str(e)
                if video.frames_status in ("pending", "processing"):
                    video.frames_status = "failed"
                    video.frames_error = str(e)
            if video.embedding_status in ("pending", "processing"):
                video.embedding_status = "failed"
                video.embedding_error = str(e)
            db.flush()  # Use flush to keep session alive for subsequent operations
            total_elapsed = int(_time.perf_counter() - t_total_start)
            try:
                self._upsert_job(
                    db,
                    video_id,
                    status="failed",
                    ended_at=datetime.utcnow(),
                    elapsed_seconds=total_elapsed,
                    current_stage=(
                        "Required transcript/frame processing failed"
                        if video_ready
                        else "Video validation failed"
                    ),
                    error_message=str(e),
                )
            except Exception:
                logger.exception(
                    "Could not finalize processing job for video %s",
                    video_id,
                )
            logger.error(f"Failed processing video {video_id}: {e}", exc_info=True)

        finally:
            # Requirement 11: Clean temporary files after processing
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
            db.close()


# Singleton processor instance
video_processor = VideoProcessorService()
