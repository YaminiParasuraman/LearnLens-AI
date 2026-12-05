"""Exercise the local-first speech transcription pipeline on a sample lecture."""
import sys
import tempfile
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.services.transcription_service import transcription_service
from app.utils.ffmpeg import extract_audio


def main():
    video_path = backend_dir / "data" / "uploads" / "videoplayback (1).m4v"
    if not video_path.is_file():
        raise FileNotFoundError(f"Sample video not found: {video_path}")

    with tempfile.TemporaryDirectory(prefix="local_audio_stt_") as temp_dir:
        audio_path = Path(temp_dir) / "sample_audio.wav"
        if not extract_audio(video_path, audio_path):
            raise RuntimeError("FFmpeg could not extract audio from the sample video.")

        segments = transcription_service.transcribe_audio(
            audio_path=audio_path,
            video_title=video_path.stem,
        )
        if not segments:
            raise RuntimeError("Transcription produced no segments.")

        print(f"Transcription produced {len(segments)} segments.")
        for segment in segments[:5]:
            print(
                f"[{segment['start_time']:.1f}-{segment['end_time']:.1f}] "
                f"{segment['text'][:120]}"
            )


if __name__ == "__main__":
    main()
