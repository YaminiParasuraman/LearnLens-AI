import os
from unittest.mock import MagicMock, patch

from scripts import local_youtube_worker


CFG = {
    "backend_url": "https://example.onrender.com",
    "token": "test-token",
    "worker_id": "win-test-1",
    "poll_interval": 5,
}


def test_run_worker_once_no_job():
    client = MagicMock()
    client.post.return_value.json.return_value = {"job": None}
    assert local_youtube_worker.run_worker_once(client, CFG) is False


def test_process_job_captions_and_complete(tmp_path):
    client = MagicMock()
    frame_file = tmp_path / "frame_0001.jpg"
    frame_file.write_bytes(b"jpeg-bytes")

    job = {
        "job_id": 10,
        "video_id": 99,
        "source_url": "https://youtu.be/dQw4w9WgXcQ",
        "frame_interval": 10,
        "title": "Test",
    }

    with patch.object(local_youtube_worker, "fetch_youtube_metadata", return_value={"title": "YT Title", "duration": 30.0}), \
         patch.object(local_youtube_worker, "fetch_youtube_captions", return_value=[{"start_time": 0.0, "end_time": 2.0, "text": "Hi", "source_type": "youtube_captions"}]), \
         patch.object(local_youtube_worker, "download_youtube_video", return_value=True), \
         patch.object(local_youtube_worker, "extract_frames", return_value=[{"file_path": str(frame_file), "timestamp_seconds": 0.0}]):
        local_youtube_worker.process_job(client, CFG, job)

    complete_calls = [c for c in client.post.call_args_list if "/complete" in c.args[0]]
    assert len(complete_calls) == 1
    payload = complete_calls[0].kwargs["json"]
    assert payload["worker_id"] == "win-test-1"
    assert len(payload["segments"]) == 1
    assert len(payload["frames"]) == 1


def test_process_job_failure_reports_fail():
    client = MagicMock()
    job = {
        "job_id": 11,
        "video_id": 100,
        "source_url": "https://youtu.be/dQw4w9WgXcQ",
        "frame_interval": 10,
    }

    with patch.object(local_youtube_worker, "fetch_youtube_metadata", side_effect=RuntimeError("meta err")), \
         patch.object(local_youtube_worker, "fetch_youtube_captions", return_value=None), \
         patch.object(local_youtube_worker, "download_youtube_audio", return_value=False):
        local_youtube_worker.process_job(client, CFG, job)

    fail_calls = [c for c in client.post.call_args_list if "/fail" in c.args[0]]
    assert len(fail_calls) == 1
    assert "Failed to download YouTube audio" in fail_calls[0].kwargs["json"]["error_message"]


def test_process_job_passes_path_objects_to_extract_frames(tmp_path):
    from pathlib import Path
    client = MagicMock()
    frame_file = tmp_path / "frame_0001.jpg"
    frame_file.write_bytes(b"jpeg-bytes")

    seen_args = []

    def fake_extract(video_path, output_dir, interval_seconds=10):
        seen_args.append((video_path, output_dir))
        assert isinstance(video_path, Path)
        assert isinstance(output_dir, Path)
        output_dir.mkdir(parents=True, exist_ok=True)
        return [{"file_path": str(frame_file), "timestamp_seconds": 0.0}]

    job = {
        "job_id": 12,
        "video_id": 101,
        "source_url": "https://youtu.be/dQw4w9WgXcQ",
        "frame_interval": 10,
    }

    with patch.object(local_youtube_worker, "fetch_youtube_metadata", return_value={"title": "YT", "duration": 10.0}), \
         patch.object(local_youtube_worker, "fetch_youtube_captions", return_value=[{"start_time": 0.0, "end_time": 1.0, "text": "Hi", "source_type": "youtube_captions"}]), \
         patch.object(local_youtube_worker, "download_youtube_video", return_value=True), \
         patch.object(local_youtube_worker, "extract_frames", side_effect=fake_extract):
        local_youtube_worker.process_job(client, CFG, job)

    assert len(seen_args) == 1


def test_extract_frames_39_vs_40_boundary(tmp_path):
    """A 390.1s video with 10s interval should expect at least 39 frames, not 40."""
    from app.utils import ffmpeg as ffmpeg_utils

    video_file = tmp_path / "sample.mp4"
    video_file.write_bytes(b"fake")
    out_dir = tmp_path / "frames"

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            from PIL import Image
            temp_dir = os.path.dirname(cmd[-1])
            img = Image.new("RGB", (16, 16), color="red")
            for i in range(1, 40):
                p = os.path.join(temp_dir, f"frame_{i:04d}.jpg")
                img.save(p, "JPEG")
            self.returncode = 0
            self.stderr = []
            self.stdout = None

        def wait(self, timeout=None):
            return 0

        def poll(self):
            return 0

        def kill(self):
            pass

    with patch.object(ffmpeg_utils, "get_video_duration", return_value=390.1), \
         patch.object(ffmpeg_utils.subprocess, "Popen", FakePopen):
        frames = ffmpeg_utils.extract_frames(video_file, out_dir, interval_seconds=10)

    assert len(frames) == 39
