import tempfile
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from app.services.transcription_service import TranscriptionService


def test_faster_whisper_receives_pcm_samples_without_reopening_the_wav():
    with tempfile.TemporaryDirectory(prefix="learnlens-transcription-test-") as tmp_dir:
        audio_path = Path(tmp_dir) / "audio.wav"
        with wave.open(str(audio_path), "wb") as audio_file:
            audio_file.setnchannels(1)
            audio_file.setsampwidth(2)
            audio_file.setframerate(16000)
            audio_file.writeframes(np.array([0, 16384, -16384], dtype="<i2").tobytes())

        class FakeModel:
            def transcribe(self, audio, **_kwargs):
                self.audio = audio
                return (
                    iter([SimpleNamespace(start=0.0, end=0.5, text=" lecture audio ")]),
                    SimpleNamespace(duration=0.5, language="en"),
                )

        service = TranscriptionService()
        model = FakeModel()
        with patch.object(service, "_get_faster_whisper_model", return_value=model):
            segments = service._transcribe_with_faster_whisper(audio_path)

    np.testing.assert_allclose(model.audio, np.array([0.0, 0.5, -0.5], dtype=np.float32))
    assert segments == [
        {
            "segment_id": "#100",
            "start_time": 0.0,
            "end_time": 0.5,
            "text": "lecture audio",
        }
    ]
