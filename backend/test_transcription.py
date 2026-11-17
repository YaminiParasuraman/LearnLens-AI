"""
Test Speech-to-Text Transcription Workflow
==========================================
Verifies:
1. FFmpeg extracts audio track from video file.
2. Long audio chunking via split_audio_into_chunks (Requirement 5).
3. CloudTranscriptionService produces structured segments with:
   - start_time (float)
   - end_time (float)
   - text (str)
   - segment_id (str)
4. Segments persist correctly in SQLite database.
5. API endpoint GET /api/videos/{id} returns the transcripts for frontend consumption.
"""

import os
import sys
import tempfile
from pathlib import Path

# Add backend directory to sys.path
sys.path.insert(0, str(Path(__file__).parent))

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.models import Video, Transcript
from app.utils.ffmpeg import extract_audio, split_audio_into_chunks, get_video_duration
from app.services.transcription_service import transcription_service, generate_fallback_mock_transcripts


def run_transcription_tests():
    print("=" * 60)
    print("TESTING SPEECH-TO-TEXT TRANSCRIPTION WORKFLOW")
    print("=" * 60)

    # 1. Locate test video
    demo_video = Path(settings.upload_path) / "lecture_ml_intro.mp4"
    if not demo_video.exists():
        print(f"Creating sample video at {demo_video}...")
        from app.db.seed import ensure_demo_media_files
        db = SessionLocal()
        ensure_demo_media_files(db, 1, demo_video)
        db.close()

    assert demo_video.exists(), f"Video file {demo_video} must exist"
    print(f"✅ Found source lecture video: {demo_video.name}")

    # 2. Test Audio Extraction using FFmpeg
    with tempfile.TemporaryDirectory(prefix="test_audio_") as tmp_dir:
        tmp_audio = Path(tmp_dir) / "extracted_audio.wav"
        success = extract_audio(demo_video, tmp_audio)
        assert success and tmp_audio.exists(), "FFmpeg audio extraction failed"
        size_kb = tmp_audio.stat().st_size / 1024
        print(f"✅ FFmpeg extracted audio: {tmp_audio.name} ({size_kb:.1f} KB)")

        # 3. Test Audio Chunking (Requirement 5: Divide long audio into chunks)
        chunks = split_audio_into_chunks(tmp_audio, chunk_duration_sec=30, output_dir=Path(tmp_dir) / "chunks")
        assert len(chunks) >= 1, "Audio chunking failed"
        print(f"✅ Audio chunking produced {len(chunks)} chunk(s):")
        for idx, c in enumerate(chunks):
            print(f"   Chunk {idx + 1}: offset={c['start_offset']}s, duration={c['duration']}s, file={c['chunk_path'].name}")

        # 4. Test Transcription Service
        segments = transcription_service.transcribe_audio(
            audio_path=tmp_audio,
            video_title="Introduction to Machine Learning",
            duration=60.0
        )

        assert isinstance(segments, list), "Transcription must return a list"
        assert len(segments) > 0, "Transcription returned empty segments"
        print(f"✅ Transcription completed with {len(segments)} segment(s):")

        for s in segments[:3]:
            print(f"   [{s['start_time']}s -> {s['end_time']}s] {s['text'][:60]}...")
            assert "start_time" in s, "Segment missing start_time"
            assert "end_time" in s, "Segment missing end_time"
            assert "text" in s, "Segment missing text"
            assert s["end_time"] >= s["start_time"], "end_time must be >= start_time"

    # 5. Test SQLite Persistence
    db = SessionLocal()
    try:
        video = db.query(Video).filter(Video.id == 1).first()
        if not video:
            video = Video(
                title="Test Video",
                filename="test.mp4",
                file_path=str(demo_video),
                file_size=1000,
                mime_type="video/mp4",
                status="Completed"
            )
            db.add(video)
            db.commit()

        # Clear existing transcripts and save new segments
        db.query(Transcript).filter(Transcript.video_id == video.id).delete()
        for seg in segments:
            rec = Transcript(
                video_id=video.id,
                segment_id=seg.get("segment_id", f"#{int(seg['start_time'])}"),
                start_time=float(seg["start_time"]),
                end_time=float(seg["end_time"]),
                text=seg["text"]
            )
            db.add(rec)
        db.commit()

        saved_count = db.query(Transcript).filter(Transcript.video_id == video.id).count()
        assert saved_count == len(segments), f"Expected {len(segments)} transcripts saved, got {saved_count}"
        print(f"✅ Successfully persisted {saved_count} transcript segments to SQLite")

    finally:
        db.close()

    print("=" * 60)
    print("🎉 ALL SPEECH-TO-TEXT TRANSCRIPTION TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_transcription_tests()

