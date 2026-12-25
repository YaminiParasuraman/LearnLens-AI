import io
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from app.utils.ffmpeg import (
    FrameExtractionError,
    extract_frames,
    get_ffmpeg_binary,
    get_video_duration,
)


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

    def test_video_duration_probe_uses_video_stream_metadata(self):
        self.assertAlmostEqual(get_video_duration(self.video_path), 1200, places=1)

    def test_extracts_av1_frames_as_valid_jpegs(self):
        av1_video = self.test_root / "av1_sample.mp4"
        result = subprocess.run(
            [
                get_ffmpeg_binary(),
                "-y",
                "-f", "lavfi",
                "-i", "color=c=red:s=320x240:r=1:d=10",
                "-c:v", "libaom-av1",
                "-cpu-used", "8",
                "-crf", "45",
                "-b:v", "0",
                "-pix_fmt", "yuv420p",
                str(av1_video),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if result.returncode != 0:
            self.skipTest(
                "FFmpeg does not provide libaom-av1 encoding: "
                + result.stderr.decode("utf-8", errors="replace")[-500:]
            )

        output_dir = self.test_root / "av1_frames"
        frames = extract_frames(
            av1_video,
            output_dir,
            interval_seconds=5,
            duration_seconds=10,
        )

        self.assertEqual([frame["timestamp"] for frame in frames], [0, 5])
        for frame in frames:
            with Image.open(frame["file_path"]) as image:
                image.verify()

    def test_failed_extraction_preserves_existing_frames(self):
        output_dir = self.test_root / "invalid_video_frames"
        output_dir.mkdir()
        (output_dir / "frame_0001.jpg").write_bytes(b"stale")
        invalid_video = self.test_root / "invalid.mp4"
        invalid_video.write_bytes(b"not a video")

        with self.assertRaisesRegex(RuntimeError, "FFmpeg frame extraction failed"):
            extract_frames(invalid_video, output_dir, interval_seconds=5)

        self.assertEqual(
            (output_dir / "frame_0001.jpg").read_bytes(),
            b"stale",
        )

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
            def __init__(self, return_code=0):
                self.stdout = io.StringIO(
                    "out_time_us=N/A\nprogress=continue\n"
                    "out_time_us=500000\nprogress=end\n"
                )
                self.stderr = io.StringIO("")
                self.returncode = return_code

            def wait(self, timeout=None):
                if timeout is None:
                    raise AssertionError("FFmpeg wait must be bounded by a timeout.")
                return self.returncode

            def poll(self):
                return self.returncode

        def fake_popen(command, **_kwargs):
            self.assertTrue(
                _kwargs.get("creationflags") or _kwargs.get("start_new_session")
            )
            output_pattern = Path(command[-1])
            for index in (1, 2):
                Image.new("RGB", (16, 16), "blue").save(
                    output_pattern.with_name(f"frame_{index:04d}.jpg")
                )
            return FakeProcess()

        with patch("app.utils.ffmpeg.subprocess.Popen", side_effect=fake_popen):
            frames = extract_frames(
                self.video_path,
                output_dir,
                interval_seconds=5,
                duration_seconds=10,
                progress_callback=progress_values.append,
            )

        self.assertEqual(len(frames), 2)
        self.assertEqual(progress_values, [0.05, 1.0])

    def test_retries_sigint_and_publishes_only_valid_jpegs(self):
        output_dir = self.test_root / "frames_after_interrupt"
        processes = []
        progress_values = []

        class FakeProcess:
            def __init__(self, return_code):
                self.stdout = io.StringIO("")
                self.stderr = io.StringIO("")
                self.returncode = return_code

            def wait(self, timeout=None):
                if timeout is None:
                    raise AssertionError("FFmpeg wait must be bounded by a timeout.")
                return self.returncode

            def poll(self):
                return self.returncode

        def fake_popen(command, **_kwargs):
            self.assertTrue(
                _kwargs.get("creationflags") or _kwargs.get("start_new_session")
            )
            output_pattern = Path(command[-1])
            if not processes:
                Image.new("RGB", (16, 16), "blue").save(
                    output_pattern.with_name("frame_0001.jpg")
                )
                process = FakeProcess(-signal.SIGINT)
            else:
                for index in (1, 2):
                    Image.new("RGB", (16, 16), "green").save(
                        output_pattern.with_name(f"frame_{index:04d}.jpg")
                    )
                process = FakeProcess(0)
            processes.append(process)
            return process

        with patch("app.utils.ffmpeg.subprocess.Popen", side_effect=fake_popen):
            frames = extract_frames(
                self.video_path,
                output_dir,
                interval_seconds=5,
                duration_seconds=10,
                progress_callback=progress_values.append,
            )

        self.assertEqual(len(processes), 2)
        self.assertEqual([frame["frame_index"] for frame in frames], [1, 2])
        self.assertEqual(
            len(list(output_dir.glob("frame_*.jpg"))),
            2,
        )

    def test_failed_retries_expose_and_preserve_valid_partial_frames(self):
        output_dir = self.test_root / "frames_after_failed_retries"
        processes = []
        progress_values = []

        class FakeProcess:
            def __init__(self):
                self.stdout = io.StringIO("")
                self.stderr = io.StringIO("Exiting normally, received signal 2.\n")
                self.returncode = 255

            def wait(self, timeout=None):
                if timeout is None:
                    raise AssertionError("FFmpeg wait must be bounded by a timeout.")
                return self.returncode

            def poll(self):
                return self.returncode

        def fake_popen(command, **_kwargs):
            self.assertTrue(
                _kwargs.get("creationflags") or _kwargs.get("start_new_session")
            )
            if not processes:
                output_pattern = Path(command[-1])
                Image.new("RGB", (16, 16), "red").save(
                    output_pattern.with_name("frame_0001.jpg")
                )
            processes.append(FakeProcess())
            return processes[-1]

        with patch("app.utils.ffmpeg.subprocess.Popen", side_effect=fake_popen):
            with self.assertRaises(FrameExtractionError) as raised:
                extract_frames(
                    self.video_path,
                    output_dir,
                    interval_seconds=5,
                    duration_seconds=10,
                    progress_callback=progress_values.append,
                )

        self.assertEqual(len(processes), 2)
        self.assertEqual(
            [frame["frame_index"] for frame in raised.exception.frames_metadata],
            [1],
        )
        with Image.open(output_dir / "frame_0001.jpg") as image:
            image.verify()

    def test_timeout_terminates_process_and_retries_once(self):
        output_dir = self.test_root / "frames_after_timeout"
        processes = []
        progress_values = []

        class FakeProcess:
            def __init__(self, timed_out):
                self.stdout = io.StringIO("")
                self.stderr = io.StringIO("")
                self.returncode = None
                self.timed_out = timed_out

            def wait(self, timeout=None):
                if timeout is None:
                    raise AssertionError("FFmpeg wait must be bounded by a timeout.")
                if self.timed_out and self.returncode is None:
                    raise subprocess.TimeoutExpired("ffmpeg", timeout)
                return self.returncode

            def poll(self):
                return self.returncode

            def terminate(self):
                self.returncode = -signal.SIGTERM

            def kill(self):
                self.returncode = -signal.SIGKILL

        def fake_popen(command, **_kwargs):
            self.assertTrue(
                _kwargs.get("creationflags") or _kwargs.get("start_new_session")
            )
            output_pattern = Path(command[-1])
            if not processes:
                process = FakeProcess(timed_out=True)
            else:
                for index in (1, 2):
                    Image.new("RGB", (16, 16), "yellow").save(
                        output_pattern.with_name(f"frame_{index:04d}.jpg")
                    )
                process = FakeProcess(timed_out=False)
                process.returncode = 0
            processes.append(process)
            return process

        with patch("app.utils.ffmpeg.subprocess.Popen", side_effect=fake_popen):
            frames = extract_frames(
                self.video_path,
                output_dir,
                interval_seconds=5,
                duration_seconds=10,
                timeout_seconds=0.01,
                progress_callback=progress_values.append,
            )

        self.assertEqual(len(processes), 2)
        self.assertEqual(len(frames), 2)

    def test_incomplete_successful_exit_is_not_marked_as_extracted(self):
        output_dir = self.test_root / "frames_incomplete_exit"
        processes = []
        progress_values = []

        class FakeProcess:
            def __init__(self):
                self.stdout = io.StringIO("")
                self.stderr = io.StringIO("")
                self.returncode = 0

            def wait(self, timeout=None):
                if timeout is None:
                    raise AssertionError("FFmpeg wait must be bounded by a timeout.")
                return self.returncode

            def poll(self):
                return self.returncode

        def fake_popen(command, **_kwargs):
            self.assertTrue(
                _kwargs.get("creationflags") or _kwargs.get("start_new_session")
            )
            output_pattern = Path(command[-1])
            Image.new("RGB", (16, 16), "cyan").save(
                output_pattern.with_name("frame_0001.jpg")
            )
            processes.append(FakeProcess())
            return processes[-1]

        with patch("app.utils.ffmpeg.subprocess.Popen", side_effect=fake_popen):
            with self.assertRaisesRegex(
                FrameExtractionError,
                "expected at least 2",
            ) as raised:
                extract_frames(
                    self.video_path,
                    output_dir,
                    interval_seconds=5,
                    duration_seconds=10,
                    progress_callback=progress_values.append,
                )

        self.assertEqual(len(processes), 2)
        self.assertEqual(
            [frame["frame_index"] for frame in raised.exception.frames_metadata],
            [1],
        )

    def test_unknown_duration_does_not_mark_successful_output_as_complete(self):
        output_dir = self.test_root / "frames_unknown_duration"

        class FakeProcess:
            stdout = io.StringIO("")
            stderr = io.StringIO("")
            returncode = 0

            def wait(self, timeout=None):
                if timeout is None:
                    raise AssertionError("FFmpeg wait must be bounded by a timeout.")
                return self.returncode

            def poll(self):
                return self.returncode

        def fake_popen(command, **_kwargs):
            output_pattern = Path(command[-1])
            Image.new("RGB", (16, 16), "cyan").save(
                output_pattern.with_name("frame_0001.jpg")
            )
            return FakeProcess()

        with patch("app.utils.ffmpeg.get_video_duration", return_value=None):
            with patch("app.utils.ffmpeg.subprocess.Popen", side_effect=fake_popen):
                with self.assertRaisesRegex(
                    FrameExtractionError,
                    "Unable to determine video duration",
                ):
                    extract_frames(self.video_path, output_dir, interval_seconds=5)


if __name__ == "__main__":
    unittest.main()
