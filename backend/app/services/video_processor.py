import json
import logging
import os
import shutil
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import List

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.models import Video, Transcript, VideoFrame, StudyNote, Quiz, ProcessingJob
from app.utils.ffmpeg import extract_audio, extract_frames, get_video_duration, format_seconds
from app.services.transcription_service import transcription_service
from app.services.rag_service import rag_service
from app.services.ocr_service import ocr_service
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
    - Extracts 30-second frames scaled to max 640px width (Requirement 5 & 6).
    - Records frame timestamps and metadata in SQLite (Requirement 7).
    - Updates status: Uploaded -> Processing -> Completed / Failed (Requirement 8).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._queue_lock = threading.Lock()
        self._active_videos = set()
        self._executor = __import__("concurrent.futures").futures.ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="video_worker"
        )

    def _run_with_lock(self, video_id: int, frame_interval: int = 15):
        try:
            with self._lock:
                self._process_video(video_id, frame_interval=frame_interval)
        finally:
            with self._queue_lock:
                self._active_videos.discard(video_id)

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
            setattr(job, k, v)
        job.last_heartbeat_at = datetime.utcnow()
        db.commit()
        return job

    def process_video_task(self, video_id: int, frame_interval: int = 15):
        """
        Lightweight, bounded background job queue (1 worker for 8 GB RAM).
        Prevents duplicate jobs for the same video_id and returns immediately.
        """
        with self._queue_lock:
            if video_id in self._active_videos:
                logger.info(f"Video {video_id} is already queued or processing; skipping duplicate job.")
                return
            self._active_videos.add(video_id)
        db = SessionLocal()
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            self._upsert_job(
                db,
                video_id,
                user_id=video.owner_user_id if video else None,
                create_new=True,
                status="queued",
                current_stage="Queued for processing",
                started_at=None,
                ended_at=None,
                elapsed_seconds=0,
                error_message=None,
            )
        except Exception:
            pass
        finally:
            db.close()
        self._executor.submit(self._run_with_lock, video_id, frame_interval)

    def _process_video(self, video_id: int, frame_interval: int = 30):
        import time as _time
        t_total_start = _time.perf_counter()
        db = SessionLocal()
        temp_dir = None
        try:
            video = db.query(Video).filter(Video.id == video_id).first()
            if not video:
                logger.warning(f"Video {video_id} not found for processing.")
                return

            # Update status to Processing
            video.status = "Processing"
            video.error_message = None
            db.commit()
            self._upsert_job(
                db,
                video_id,
                user_id=video.owner_user_id,
                status="processing",
                started_at=datetime.utcnow(),
                ended_at=None,
                elapsed_seconds=0,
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

                # 1. Fetch public metadata (title, duration)
                try:
                    meta = fetch_youtube_metadata(video.source_url or video.file_path)
                    if meta.get("title") and (video.title.startswith("YouTube Lecture") or not video.title):
                        video.title = meta["title"]
                    if meta.get("duration") and meta["duration"] > 0:
                        video.duration = meta["duration"]
                    db.commit()
                except Exception as meta_err:
                    logger.warning(f"Failed to fetch YouTube metadata for {video_id}: {meta_err}")

                # 2. Extract Captions / Transcripts
                self._upsert_job(db, video_id, current_stage="Generating transcript")
                segments = None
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
                            duration=video.duration or 60.0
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
                db.commit()
                logger.info(f"Saved {len(segments)} YouTube transcript segments for video {video_id}")

                # 4. Extract frames from YouTube video if legitimately accessible
                base_interval = max(30, frame_interval if frame_interval else 30)
                interval = max(base_interval, int((video.duration or 0) / 20)) if video.duration else base_interval
                # Store frames in user-isolated folder if owner exists, else fallback to video_id
                user_id_folder = str(video.owner_user_id) if video.owner_user_id else "global"
                frames_dir = settings.frames_path / user_id_folder / str(video_id)
                frames_dir.mkdir(parents=True, exist_ok=True)
                for old_frame in frames_dir.glob("frame_*.jpg"):
                    try:
                        old_frame.unlink()
                    except Exception:
                        pass
                db.query(VideoFrame).filter(VideoFrame.video_id == video_id).delete()
                db.commit()

                try:
                    self._upsert_job(db, video_id, current_stage="Extracting video frames")
                    logger.info(f"Extracting frames for YouTube video {video_id} (interval={interval}s)...")
                    yt_temp_dir = tempfile.mkdtemp(prefix=f"rag_yt_frames_{video_id}_")
                    yt_video_template = os.path.join(yt_temp_dir, "video.%(ext)s")
                    download_video_ok = download_youtube_video(video.source_url or video.file_path, yt_video_template)
                    if download_video_ok:
                        candidate_vids = list(Path(yt_temp_dir).glob("video.*"))
                        if candidate_vids and candidate_vids[0].exists():
                            yt_video_file = candidate_vids[0]
                            frames_meta = extract_frames(
                                video_path=yt_video_file,
                                output_dir=frames_dir,
                                interval_seconds=interval,
                                max_width=640
                            )
                            for f in frames_meta:
                                frame_record = VideoFrame(
                                    video_id=video_id,
                                    frame_index=f["frame_index"],
                                    timestamp=f["timestamp"],
                                    timestamp_formatted=f["timestamp_formatted"],
                                    filename=f["filename"],
                                    file_path=f["file_path"]
                                )
                                db.add(frame_record)
                            db.commit()
                            logger.info(f"Saved {len(frames_meta)} extracted frames for YouTube video {video_id}")

                            # 4b. Perform lightweight Tesseract OCR on extracted frames
                            if ocr_service.is_available:
                                self._upsert_job(db, video_id, current_stage="Performing OCR")
                                logger.info(f"Running Tesseract OCR on {len(frames_meta)} frames for YouTube video {video_id}...")
                                saved_frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.frame_index.asc()).all()
                                previous_ocr_text = None
                                ocr_detected_count = 0
                                for frame_rec in saved_frames:
                                    f_path = Path(frame_rec.file_path)
                                    extracted_text = ocr_service.extract_text_from_frame(f_path)
                                    # Filter duplicate consecutive frame text to keep OCR clean
                                    if extracted_text and extracted_text == previous_ocr_text:
                                        frame_rec.ocr_text = None
                                    else:
                                        frame_rec.ocr_text = extracted_text
                                        if extracted_text:
                                            previous_ocr_text = extracted_text
                                            ocr_detected_count += 1
                                db.commit()
                                logger.info(f"Tesseract OCR completed for video {video_id}: text detected on {ocr_detected_count} frames.")
                    # Clean up downloaded temporary video
                    shutil.rmtree(yt_temp_dir, ignore_errors=True)
                except Exception as frame_err:
                    logger.warning(f"Could not extract visual frames for YouTube video {video_id}: {frame_err}")

                # Index RAG chunks (transcripts and frames)
                self._upsert_job(db, video_id, current_stage="Creating embeddings")
                try:
                    rag_service.index_video_transcripts(video_id, db)
                except Exception as rag_err:
                    logger.warning(f"Failed to auto-index RAG chunks for YouTube video {video_id}: {rag_err}")

                self._upsert_job(db, video_id, current_stage="Building RAG index")
                try:
                    rag_service.index_video_frames(video_id, db)
                except Exception as frame_rag_err:
                    logger.warning(f"Failed to auto-index visual frames for YouTube video {video_id}: {frame_rag_err}")

                # Mark Completed
                video.status = "Completed"
                video.error_message = None
                db.commit()
                total_elapsed = int(_time.perf_counter() - t_total_start)
                self._upsert_job(
                    db,
                    video_id,
                    status="completed",
                    ended_at=datetime.utcnow(),
                    elapsed_seconds=total_elapsed,
                    current_stage="Processing completed",
                    error_message=None,
                )
                logger.info(f"Successfully processed YouTube video {video_id}.")
                return

            # ─── CASE B: Local Uploaded Video File Processing ─────────────────
            video_path = Path(video.file_path)
            if not video_path.exists():
                raise FileNotFoundError(f"Source video file not found at {video_path}")

            # 1. Probe duration if missing
            if not video.duration or video.duration <= 0:
                probed_duration = get_video_duration(video_path)
                video.duration = probed_duration or 60.0
                db.commit()

            # 2 & 3. Run Audio+Transcription and FrameExtraction+OCR concurrently (max_workers=2 for 8 GB RAM)
            temp_dir = tempfile.mkdtemp(prefix=f"rag_video_{video_id}_")
            temp_audio_path = Path(temp_dir) / "extracted_audio.wav"

            user_id_folder = str(video.owner_user_id) if video.owner_user_id else "global"
            frames_dir = settings.frames_path / user_id_folder / str(video_id)
            frames_dir.mkdir(parents=True, exist_ok=True)
            for old_frame in frames_dir.glob("frame_*.jpg"):
                old_frame.unlink()
            db.query(VideoFrame).filter(VideoFrame.video_id == video_id).delete()
            db.commit()

            existing_transcripts = db.query(Transcript).filter(Transcript.video_id == video_id).all()
            has_real_transcripts = False
            if existing_transcripts:
                mock_patterns = [
                    "Welcome to this session on",
                    "Let us examine the architecture",
                    "Here we can observe how information flows",
                    "Notice the specific parameters",
                    "To summarize this segment"
                ]
                first_text = existing_transcripts[0].text if existing_transcripts else ""
                is_mock = any(pat in first_text for pat in mock_patterns)
                has_real_transcripts = not is_mock
                if is_mock:
                    db.query(Transcript).filter(Transcript.video_id == video_id).delete()
                    db.commit()

            adaptive_interval = max(
                settings.FRAME_INTERVAL_SECONDS,
                int((video.duration or 0) / 20)
            ) if video.duration else settings.FRAME_INTERVAL_SECONDS

            def _run_audio_and_stt():
                if has_real_transcripts:
                    return []
                extract_audio(video_path, temp_audio_path)
                logger.info(f"Audio extracted for video {video_id}")
                return transcription_service.transcribe_audio(
                    audio_path=temp_audio_path,
                    video_title=video.title,
                    duration=video.duration or 60.0
                )

            def _run_frames_and_ocr():
                f_meta = extract_frames(
                    video_path=video_path,
                    output_dir=frames_dir,
                    interval_seconds=adaptive_interval,
                    max_width=settings.FRAME_MAX_WIDTH
                )
                logger.info(f"Extracted {len(f_meta)} frames for video {video_id}")
                if ocr_service.is_available and f_meta:
                    prev_ocr = None
                    for item in f_meta:
                        txt = ocr_service.extract_text_from_frame(Path(item["file_path"]))
                        if txt and txt == prev_ocr:
                            item["ocr_text"] = None
                        else:
                            item["ocr_text"] = txt
                            if txt:
                                prev_ocr = txt
                return f_meta

            from concurrent.futures import ThreadPoolExecutor
            self._upsert_job(db, video_id, current_stage="Generating transcript & extracting video frames")
            with ThreadPoolExecutor(max_workers=2) as pipeline_pool:
                fut_audio = pipeline_pool.submit(_run_audio_and_stt)
                fut_frames = pipeline_pool.submit(_run_frames_and_ocr)
                segments = fut_audio.result()
                frames_meta = fut_frames.result()

            # 4. Persist frames + OCR results on main DB session
            for f in frames_meta:
                db.add(VideoFrame(
                    video_id=video_id,
                    frame_index=f["frame_index"],
                    timestamp=f["timestamp"],
                    timestamp_formatted=f["timestamp_formatted"],
                    filename=f["filename"],
                    file_path=f["file_path"],
                    ocr_text=f.get("ocr_text")
                ))
            db.commit()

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
            db.commit()
            self._upsert_job(db, video_id, current_stage="Creating embeddings")
            try:
                rag_service.index_video_transcripts(video_id, db)
            except Exception as rag_err:
                logger.warning(f"Failed to auto-index RAG chunks for video {video_id}: {rag_err}")

            # 6b. Index visual frames with descriptions and embeddings (Multimodal RAG)
            self._upsert_job(db, video_id, current_stage="Building RAG index")
            try:
                rag_service.index_video_frames(video_id, db)
            except Exception as frame_err:
                logger.warning(f"Failed to auto-index visual frames for video {video_id}: {frame_err}")

            # 7. Generate initial study notes if empty
            if db.query(StudyNote).filter(StudyNote.video_id == video_id).count() == 0:
                note1 = StudyNote(
                    video_id=video_id,
                    title=f"1. {video.title} Overview",
                    description="Core principles and introductory lecture concepts...",
                    timestamp="00:00"
                )
                note2 = StudyNote(
                    video_id=video_id,
                    title="2. Key Structural Components",
                    description="Detailed breakdown of layers and interactions...",
                    timestamp="00:30"
                )
                db.add_all([note1, note2])

            # 7. Generate initial quiz if empty
            if db.query(Quiz).filter(Quiz.video_id == video_id).count() == 0:
                quiz = Quiz(
                    video_id=video_id,
                    question=f"What is the primary topic discussed in {video.title}?",
                    options=json.dumps([
                        {"id": "A", "text": "Operating system architecture"},
                        {"id": "B", "text": f"Foundations of {video.title}"},
                        {"id": "C", "text": "Relational database indexing"}
                    ]),
                    correct_answer="B",
                    explanation=f"The lecture specifically introduces and analyzes {video.title}."
                )
                db.add(quiz)

            # 8. Mark processing Completed (Requirement 8)
            video.status = "Completed"
            db.commit()
            total_elapsed = _time.perf_counter() - t_total_start
            self._upsert_job(
                db,
                video_id,
                status="completed",
                ended_at=datetime.utcnow(),
                elapsed_seconds=int(total_elapsed),
                current_stage="Processing completed",
                error_message=None,
            )
            logger.info(f"Successfully processed video {video_id}: {len(frames_meta)} frames extracted. Total processing: {total_elapsed:.2f}s")

        except Exception as e:
            db.rollback()
            video = db.query(Video).filter(Video.id == video_id).first()
            if video:
                video.status = "Failed"
                video.error_message = str(e)
                db.commit()
            total_elapsed = int(_time.perf_counter() - t_total_start)
            try:
                self._upsert_job(
                    db,
                    video_id,
                    status="failed",
                    ended_at=datetime.utcnow(),
                    elapsed_seconds=total_elapsed,
                    current_stage="Processing failed",
                    error_message=str(e),
                )
            except Exception:
                pass
            logger.error(f"Failed processing video {video_id}: {e}", exc_info=True)

        finally:
            # Requirement 11: Clean temporary files after processing
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
            db.close()


# Singleton processor instance
video_processor = VideoProcessorService()
