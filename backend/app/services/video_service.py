from pathlib import Path
from typing import Optional
from app.utils.ffmpeg import extract_audio, get_video_duration


class VideoService:
    @staticmethod
    def process_uploaded_video(video_path: Path) -> dict:
        """
        Extracts duration and prepares the video audio track for transcription.
        Runs purely via lightweight subprocess calls to keep memory low.
        """
        duration = get_video_duration(video_path)
        audio_path = video_path.with_suffix(".wav")
        audio_extracted = extract_audio(video_path, audio_path)

        return {
            "duration": duration,
            "audio_path": str(audio_path) if audio_extracted else None,
            "ready_for_transcription": audio_extracted
        }


video_service = VideoService()

