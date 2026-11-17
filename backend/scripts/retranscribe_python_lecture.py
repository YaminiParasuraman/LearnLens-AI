"""
Retranscribe Python Lecture Script
====================================
This script:
1. Detects that video ID 2 has mock/fake transcripts
2. Clears the mock transcripts and RAG chunks
3. Re-runs real Gemini speech-to-text transcription
4. Re-indexes the RAG embedding chunks
5. Verifies the results with 5 test questions

Run with: backend\venv\Scripts\python backend\scripts\retranscribe_python_lecture.py
"""
import os
import sys
import json
import logging
import math
from pathlib import Path

# Add backend directory to path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

os.environ["GEMINI_API_KEY"] = "AQ.Ab8RN6IggswTLaZTb8pGeKTdbBBM51xVehZ5YitMsl3Sn2u0ow"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("retranscribe")

from app.db.session import SessionLocal
from app.models.models import Video, Transcript, TranscriptChunk
from app.services.transcription_service import CloudTranscriptionService
from app.services.rag_service import rag_service
from app.utils.ffmpeg import extract_audio, get_video_duration
from app.services.ai_service import cloud_ai_service


MOCK_PATTERNS = [
    "Welcome to this session on",
    "Let us examine the architecture",
    "Here we can observe how information flows",
    "Notice the specific parameters",
    "To summarize this segment",
    "key principles and practical implementations"
]


def is_mock_transcript(text: str) -> bool:
    return any(pat in text for pat in MOCK_PATTERNS)


def cosine_similarity(v1, v2):
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(a * a for a in v1))
    n2 = math.sqrt(sum(b * b for b in v2))
    if n1 == 0 or n2 == 0:
        return 0.0
    return dot / (n1 * n2)


def main():
    db = SessionLocal()
    try:
        # ─── 1. Find the Python lecture video ───────────────────────────────
        video = db.query(Video).filter(Video.id == 2).first()
        if not video:
            logger.error("Video ID 2 not found in database!")
            return

        logger.info(f"Target video: {video.title} | Status: {video.status} | File: {video.file_path}")

        # ─── 2. Check existing transcripts ──────────────────────────────────
        existing = db.query(Transcript).filter(Transcript.video_id == 2).all()
        logger.info(f"Existing transcript segments: {len(existing)}")
        if existing:
            sample = existing[0].text
            logger.info(f"First transcript sample: {sample[:100]}")
            if is_mock_transcript(sample):
                logger.warning("⚠️  Detected MOCK/FALLBACK transcripts — these contain placeholder text, not real Python content.")
                logger.info("Clearing mock transcripts and RAG chunks...")
                db.query(TranscriptChunk).filter(TranscriptChunk.video_id == 2).delete()
                db.query(Transcript).filter(Transcript.video_id == 2).delete()
                db.commit()
                logger.info("Cleared mock transcripts and old RAG chunks.")
            else:
                logger.info("Existing transcripts appear to be real. Will re-index RAG chunks only.")

        # ─── 3. Locate the video file ────────────────────────────────────────
        video_path = Path(video.file_path)
        if not video_path.exists():
            candidates = [
                backend_dir / "data" / "uploads" / "videoplayback (1).m4v",
                Path(r"C:\Users\user\Projects\learning assistent\videos\videoplayback.m4v"),
                backend_dir.parent / "videos" / "videoplayback.m4v"
            ]
            video_path = next((p for p in candidates if p.exists()), None)
            if not video_path:
                logger.error("Video file not found at any expected location!")
                return
            logger.info(f"Found video at: {video_path}")

        duration = get_video_duration(video_path)
        logger.info(f"Video duration: {duration:.1f} seconds ({duration/60:.1f} minutes)")

        # ─── 4. Extract audio ────────────────────────────────────────────────
        # Check for cached WAV first
        wav_path = video_path.with_suffix(".wav")
        if not wav_path.exists():
            logger.info(f"Extracting audio to {wav_path}...")
            success = extract_audio(video_path, wav_path)
            if not success or not wav_path.exists():
                logger.error("Audio extraction failed!")
                return
            logger.info(f"Audio extracted: {wav_path.stat().st_size:,} bytes")
        else:
            logger.info(f"Reusing cached audio: {wav_path} ({wav_path.stat().st_size:,} bytes)")

        # ─── 5. Check if we need to re-transcribe ───────────────────────────
        remaining_transcripts = db.query(Transcript).filter(Transcript.video_id == 2).count()
        if remaining_transcripts == 0:
            logger.info("Starting real Gemini speech-to-text transcription...")
            stt = CloudTranscriptionService()
            stt.gemini_api_key = os.environ["GEMINI_API_KEY"]

            if not stt.is_cloud_configured():
                logger.error("Cloud STT not configured! Check GEMINI_API_KEY.")
                return

            segments = stt.transcribe_audio(
                audio_path=wav_path,
                video_title=video.title,
                duration=duration
            )
            logger.info(f"Received {len(segments)} transcript segments from Gemini")

            if not segments:
                logger.error("Transcription returned 0 segments!")
                return

            # Check if we still got mock data (fallback was triggered)
            if is_mock_transcript(segments[0].get("text", "")):
                logger.error("❌ Transcription still returned mock data — Gemini API may be unavailable or failed.")
                logger.error("   Try running the backend server and uploading the video again, or check API connectivity.")
                return

            # Save to database
            for seg in segments:
                db.add(Transcript(
                    video_id=2,
                    segment_id=seg.get("segment_id", f"#{int(seg.get('start_time', 0))}"),
                    start_time=float(seg["start_time"]),
                    end_time=float(seg["end_time"]),
                    text=seg["text"]
                ))
            db.commit()
            logger.info(f"✅ Saved {len(segments)} real transcript segments to database")

            # Show sample
            logger.info("Sample transcripts:")
            for s in segments[:5]:
                logger.info(f"  [{s.get('start_time', 0):.0f}s-{s.get('end_time', 0):.0f}s]: {s.get('text', '')[:100]}")
        else:
            logger.info(f"Real transcripts already exist ({remaining_transcripts} segments). Skipping re-transcription.")

        # ─── 6. Re-index RAG chunks with real embeddings ─────────────────────
        logger.info("Re-indexing RAG chunks with Gemini embeddings...")
        chunks = rag_service.index_video_transcripts(2, db)
        logger.info(f"✅ Created {len(chunks)} RAG chunks with embeddings")

        if chunks:
            logger.info("Sample RAG chunks:")
            for c in chunks[:3]:
                logger.info(f"  Chunk {c.chunk_index} [{c.timestamp_formatted}]: {c.text[:100]}")

        # ─── 7. Test questions ───────────────────────────────────────────────
        logger.info("\n" + "="*60)
        logger.info("STEP 7: TESTING RAG PIPELINE")
        logger.info("="*60)

        test_questions = [
            "What is Python?",
            "What are Python variables?",
            "What are the data types in Python?",
            "Explain Python operators.",
            "What topics are covered in this lecture?"
        ]

        all_chunks = db.query(TranscriptChunk).filter(TranscriptChunk.video_id == 2).all()
        if not all_chunks:
            logger.error("No chunks found after indexing!")
            return

        for question in test_questions:
            logger.info(f"\n{'─'*50}")
            logger.info(f"Q: {question}")

            # Embed the question
            q_emb = cloud_ai_service.generate_embeddings([question])[0]

            # Score all chunks
            scored = []
            for chunk in all_chunks:
                try:
                    chunk_emb = json.loads(chunk.embedding) if chunk.embedding else []
                    sim = cosine_similarity(q_emb, chunk_emb)
                    scored.append((sim, chunk))
                except Exception:
                    pass
            scored.sort(key=lambda x: x[0], reverse=True)

            top_chunks = scored[:3]
            logger.info("Retrieved chunks (top 3):")
            for sim, chunk in top_chunks:
                logger.info(f"  Score: {sim:.4f} | [{chunk.timestamp_formatted}] | {chunk.text[:100]}")

        # ─── 8. Update video status ──────────────────────────────────────────
        video.status = "Completed"
        video.error_message = None
        db.commit()
        logger.info("\n✅ Python lecture successfully re-indexed. RAG pipeline is ready.")
        logger.info("   Start the backend server and test the chatbot in your browser.")

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
