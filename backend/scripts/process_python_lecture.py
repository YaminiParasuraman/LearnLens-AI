import os
import sys
import logging
from pathlib import Path

# Add backend directory to path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

# Set environment
os.environ["GEMINI_API_KEY"] = "AQ.Ab8RN6IggswTLaZTb8pGeKTdbBBM51xVehZ5YitMsl3Sn2u0ow"

from app.db.session import SessionLocal
from app.models.models import Video, Transcript, TranscriptChunk, VideoFrame
from app.services.transcription_service import CloudTranscriptionService
from app.services.rag_service import rag_service
from app.utils.ffmpeg import extract_audio, get_video_duration, extract_frames

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("process_python_lecture")

def main():
    db = SessionLocal()
    try:
        video = db.query(Video).filter(Video.id == 2).first()
        if not video:
            logger.error("Video ID 2 not found!")
            return

        video_path = Path(video.file_path)
        if not video_path.exists():
            # Check alternative location
            alt_path = backend_dir / "data" / "uploads" / "videoplayback (1).m4v"
            if alt_path.exists():
                video_path = alt_path
                video.file_path = str(alt_path)
            else:
                logger.error(f"Video file not found at {video_path} or {alt_path}")
                return

        logger.info(f"Target video: {video.title} ({video_path})")
        duration = get_video_duration(video_path)
        video.duration = duration
        video.title = "Python Programming Tutorial"
        db.commit()
        logger.info(f"Video duration: {duration:.2f} seconds")

        # 1. Audio Extraction
        audio_path = video_path.with_suffix(".wav")
        logger.info(f"Extracting audio using FFmpeg to {audio_path}...")
        success = extract_audio(video_path, audio_path)
        if not success or not audio_path.exists():
            logger.error("FFmpeg audio extraction failed!")
            return
        logger.info(f"Audio extracted successfully: {audio_path.stat().st_size} bytes")

        # 2. Extract frames if needed
        frames_dir = backend_dir / "data" / "frames" / "2"
        frames_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Extracting frames...")
        frames_meta = extract_frames(video_path, frames_dir, interval_seconds=30, max_width=640)
        db.query(VideoFrame).filter(VideoFrame.video_id == 2).delete()
        for f in frames_meta:
            db.add(VideoFrame(
                video_id=2,
                frame_index=f["frame_index"],
                timestamp=f["timestamp"],
                timestamp_formatted=f["timestamp_formatted"],
                filename=f["filename"],
                file_path=f["file_path"]
            ))
        db.commit()
        logger.info(f"Extracted {len(frames_meta)} frames.")

        # 3. Speech-to-Text Transcription via Gemini Cloud API
        logger.info("Starting cloud speech-to-text transcription via Gemini API...")
        stt_service = CloudTranscriptionService()
        stt_service.gemini_api_key = os.environ["GEMINI_API_KEY"]

        segments = stt_service.transcribe_audio(
            audio_path=audio_path,
            video_title=video.title,
            duration=duration
        )

        logger.info(f"Received {len(segments)} transcript segments.")
        if not segments:
            logger.error("Transcription returned 0 segments!")
            return

        for i, s in enumerate(segments[:5]):
            logger.info(f"  Segment {i+1} [{s.get('start_time')}s - {s.get('end_time')}s]: {s.get('text')[:80]}...")

        # 4. Save transcripts to database
        db.query(Transcript).filter(Transcript.video_id == 2).delete()
        for seg in segments:
            db.add(Transcript(
                video_id=2,
                segment_id=seg.get("segment_id", f"#{int(seg.get('start_time', 0))}"),
                start_time=float(seg["start_time"]),
                end_time=float(seg["end_time"]),
                text=seg["text"]
            ))
        db.commit()
        logger.info("Saved transcripts to SQLite database.")

        # 5. Index into RAG chunks with embeddings
        logger.info("Indexing transcripts into RAG vector chunks...")
        chunks = rag_service.index_video_transcripts(2, db)
        logger.info(f"Successfully generated and stored {len(chunks)} RAG chunks with embeddings.")

        # Verify chunks
        for c in chunks[:3]:
            logger.info(f"  Chunk {c.chunk_index} [{c.timestamp_formatted}]: {c.text[:80]}...")

        video.status = "Completed"
        video.error_message = None
        db.commit()
        logger.info("Video 2 processing completed successfully!")

    except Exception as e:
        logger.error(f"Error processing video: {e}", exc_info=True)
    finally:
        db.close()

if __name__ == "__main__":
    main()

