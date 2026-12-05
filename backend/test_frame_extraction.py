import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.utils.ffmpeg import extract_frames, get_ffmpeg_binary


class FrameExtractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory(prefix="frame-extraction-test-")
        cls.test_root = Path(cls.temp_dir.name)
        cls.video_path = cls.test_root / "twenty_minutes.mp4"
        ffmpeg = get_ffmpeg_binary()
        result = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f", "lavfi",
                "-i", "color=c=blue:s=320x240:r=1:d=1200",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-pix_fmt", "yuv420p",
                str(cls.video_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.decode("utf-8", errors="replace")[-1000:])

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def test_extracts_every_requested_interval_without_deduplicating_static_frames(self):
        expected_counts = {1: 1200, 5: 240, 17: 71, 120: 10}
        for interval, expected_count in expected_counts.items():
            with self.subTest(interval=interval):
                output_dir = self.test_root / f"frames_{interval}"
                frames = extract_frames(
                    self.video_path,
                    output_dir,
                    interval_seconds=interval,
                    max_width=960,
                )

                timestamps = [frame["timestamp"] for frame in frames]
                self.assertEqual(len(frames), expected_count)
                self.assertEqual(timestamps, list(range(0, 1200, interval)))
                self.assertEqual(len(list(output_dir.glob("frame_*.jpg"))), expected_count)

    def test_failed_extraction_raises_instead_of_returning_stale_frames(self):
        output_dir = self.test_root / "invalid_video_frames"
        output_dir.mkdir()
        (output_dir / "frame_0001.jpg").write_bytes(b"stale")
        invalid_video = self.test_root / "invalid.mp4"
        invalid_video.write_bytes(b"not a video")

        with self.assertRaisesRegex(RuntimeError, "FFmpeg frame extraction failed"):
            extract_frames(invalid_video, output_dir, interval_seconds=5)

        self.assertEqual(list(output_dir.glob("frame_*.jpg")), [])

    def test_reports_monotonic_processing_progress(self):
        progress_values = []
        extract_frames(
            self.video_path,
            self.test_root / "progress_frames",
            interval_seconds=300,
            max_width=960,
            duration_seconds=1200,
            progress_callback=progress_values.append,
        )

        self.assertTrue(progress_values)
        self.assertEqual(progress_values[-1], 1.0)
        self.assertEqual(progress_values, sorted(progress_values))
        self.assertTrue(all(0 <= value <= 1 for value in progress_values))

    def test_ignores_unavailable_ffmpeg_progress_timestamps(self):
        output_dir = self.test_root / "frames_with_unavailable_progress"
        progress_values = []

        class FakeProcess:
            def __init__(self):
                self.stdout = io.StringIO(
                    "out_time_us=N/A\nprogress=continue\n"
                    "out_time_us=500000\nprogress=end\n"
                )
                self.stderr = io.StringIO("")

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def wait(self):
                return 0

            def kill(self):
                pass

        def fake_popen(command, **_kwargs):
            output_pattern = Path(command[-1])
            output_pattern.with_name("frame_0001.jpg").write_bytes(b"frame")
            return FakeProcess()

        with patch("app.utils.ffmpeg.subprocess.Popen", side_effect=fake_popen):
            frames = extract_frames(
                self.video_path,
                output_dir,
                interval_seconds=5,
                duration_seconds=10,
                progress_callback=progress_values.append,
            )

        self.assertEqual(len(frames), 1)
        self.assertEqual(progress_values, [0.05, 1.0])


if __name__ == "__main__":
    unittest.main()
