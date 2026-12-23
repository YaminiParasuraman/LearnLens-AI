import json
import math
import os
import platform
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable

from PIL import Image, UnidentifiedImageError

try:
    import imageio_ffmpeg
    IMAGEIO_FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    IMAGEIO_FFMPEG = None


def get_ffmpeg_binary() -> str:
    """Returns the path to a usable ffmpeg binary."""
    if IMAGEIO_FFMPEG and Path(IMAGEIO_FFMPEG).exists():
        return IMAGEIO_FFMPEG
    which_ffmpeg = shutil.which("ffmpeg")
    if which_ffmpeg:
        return which_ffmpeg
    raise RuntimeError("FFmpeg is not installed or not in PATH.")


def get_ffprobe_binary() -> Optional[str]:
    ffmpeg_binary = (
        IMAGEIO_FFMPEG
        if IMAGEIO_FFMPEG and Path(IMAGEIO_FFMPEG).is_file()
        else shutil.which("ffmpeg")
    )
    if ffmpeg_binary:
        sibling = Path(ffmpeg_binary).with_name(
            "ffprobe.exe" if os.name == "nt" else "ffprobe"
        )
        if sibling.is_file():
            return str(sibling)
    return shutil.which("ffprobe")


def check_ffmpeg_installed() -> bool:
    """Checks if ffmpeg is available."""
    try:
        get_ffmpeg_binary()
        return True
    except Exception:
        return False


def format_seconds(seconds: float) -> str:
    """Converts seconds into MM:SS format."""
    total_sec = int(round(seconds))
    mins = total_sec // 60
    secs = total_sec % 60
    hrs = mins // 60
    if hrs > 0:
        mins = mins % 60
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def get_video_duration(video_path: Path) -> Optional[float]:
    """
    Retrieves the video-stream duration using ffprobe, with an FFmpeg banner fallback.
    """
    ffprobe_bin = get_ffprobe_binary()
    if ffprobe_bin:
        try:
            result = subprocess.run(
                [
                    ffprobe_bin,
                    "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=duration:format=duration",
                    "-of", "json",
                    str(video_path),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
                timeout=30,
            )
            if result.returncode == 0:
                probe = json.loads(result.stdout)
                if not probe.get("streams"):
                    return None
                raw_duration = (
                    probe["streams"][0].get("duration")
                    or probe.get("format", {}).get("duration")
                )
                duration = float(raw_duration)
                return duration if math.isfinite(duration) and duration > 0 else None
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            pass

    try:
        ffmpeg_bin = get_ffmpeg_binary()
        cmd = [ffmpeg_bin, "-i", str(video_path)]
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=30,
        )
        
        # Look for Duration: 00:01:23.45 in ffmpeg output
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr)
        if match:
            hours, minutes, seconds = match.groups()
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"Error determining duration for {video_path}: {e}")
    return None


def extract_audio(video_path: Path, output_audio_path: Path) -> bool:
    """
    Extracts 16kHz mono PCM WAV audio using FFmpeg as a lightweight subprocess.
    Streams to disk without buffering in RAM.
    """
    ffmpeg_bin = get_ffmpeg_binary()
    output_audio_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg_bin,
        "-y",                   # overwrite
        "-i", str(video_path),
        "-vn",                  # disable video stream
        "-acodec", "pcm_s16le", # 16-bit PCM WAV
        "-ar", "16000",         # 16 kHz sample rate
        "-ac", "1",             # mono
        str(output_audio_path)
    ]
    
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.returncode == 0 and output_audio_path.exists() and output_audio_path.stat().st_size > 0


def extract_frames(
    video_path: Path,
    output_dir: Path,
    interval_seconds: Optional[int] = None,
    max_width: Optional[int] = None,
    duration_seconds: Optional[float] = None,
    progress_callback: Optional[Callable[[float], None]] = None,
    timeout_seconds: float = 4 * 60 * 60,
) -> List[Dict[str, Any]]:
    """
    Extracts one frame at every requested interval, starting at timestamp zero.
    Resizes each frame to `max_width` (default: 960px) while preserving aspect ratio.
    """
    from app.core.config import settings
    interval_seconds = max(1, interval_seconds if interval_seconds is not None else settings.FRAME_INTERVAL_SECONDS)
    max_width = max_width if max_width is not None else settings.FRAME_MAX_WIDTH

    ffmpeg_bin = get_ffmpeg_binary()
    output_dir.mkdir(parents=True, exist_ok=True)
    vf_filter = f"fps=1/{interval_seconds},scale='min({max_width},iw)':-2"
    raw_duration = (
        duration_seconds
        if duration_seconds is not None
        else get_video_duration(video_path)
    )
    try:
        duration = float(raw_duration) if raw_duration is not None else None
    except (TypeError, ValueError) as error:
        raise FrameExtractionError("Video duration must be a positive number.") from error
    if duration is not None and (
        not math.isfinite(duration) or duration <= 0
    ):
        raise FrameExtractionError("Video duration must be a positive number.")
    expected_frame_count = (
        max(1, math.floor(duration / interval_seconds))
        if duration is not None and duration > 0
        else None
    )
    saved_partial_frames = {}
    last_error = None

    for attempt in range(2):
        with tempfile.TemporaryDirectory(
            prefix=".frame-extraction-",
            dir=output_dir,
        ) as staging_dir:
            frame_pattern = Path(staging_dir) / "frame_%04d.jpg"
            cmd = [
                ffmpeg_bin,
                "-y",
                *(["-progress", "pipe:1", "-nostats"] if progress_callback else []),
                "-threads", "1", "-filter_threads", "1",
                "-i", str(video_path),
                "-vf", vf_filter,
                "-pix_fmt", "yuvj420p",
                "-q:v", "3",
                str(frame_pattern),
            ]
            return_code, stderr, timed_out, callback_error = _run_frame_extraction(
                cmd,
                timeout_seconds=timeout_seconds,
                duration=duration,
                progress_callback=progress_callback,
            )
            staged_metadata = _discover_valid_frames(
                Path(staging_dir),
                interval_seconds,
            )
            if callback_error is not None:
                raise callback_error

            actual_indices = {
                frame["frame_index"] for frame in staged_metadata
            }
            expected_indices_present = (
                expected_frame_count is not None
                and set(range(1, expected_frame_count + 1)).issubset(actual_indices)
            )
            extraction_complete = (
                return_code == 0
                and staged_metadata
                and expected_indices_present
            )
            if extraction_complete:
                published = _publish_frames(staged_metadata, output_dir)
                published_names = {frame["filename"] for frame in published}
                for existing_frame in output_dir.glob("frame_*.jpg"):
                    if existing_frame.name not in published_names:
                        existing_frame.unlink()
                if progress_callback:
                    progress_callback(1.0)
                return published

            if staged_metadata:
                published = _publish_frames(staged_metadata, output_dir)
                saved_partial_frames.update({
                    frame["frame_index"]: frame for frame in published
                })

            if timed_out:
                message = f"FFmpeg frame extraction timed out after {timeout_seconds:g} seconds."
            elif return_code != 0:
                message = f"FFmpeg frame extraction failed: {stderr[-1000:]}"
            elif expected_frame_count is not None and not expected_indices_present:
                message = (
                    "FFmpeg produced "
                    f"{len(staged_metadata)} valid frames; expected at least "
                    f"{expected_frame_count}."
                )
            elif expected_frame_count is None:
                message = (
                    "Unable to determine video duration; frame extraction "
                    "completeness cannot be verified."
                )
            else:
                message = "FFmpeg completed without producing any valid JPEG frames."
            last_error = FrameExtractionError(
                message,
                frames_metadata=list(saved_partial_frames.values()),
                return_code=return_code,
                timed_out=timed_out,
            )

            retryable_interrupt = (
                return_code in (-signal.SIGINT, 130)
                or "received signal 2" in stderr.lower()
            )
            retryable_incomplete = (
                return_code == 0
                and expected_frame_count is not None
                and not expected_indices_present
            )
            if attempt == 0 and (
                timed_out or retryable_interrupt or retryable_incomplete
            ):
                time.sleep(0.25)
                continue
            raise last_error


class FrameExtractionError(RuntimeError):
    def __init__(
        self,
        message: str,
        frames_metadata: Optional[List[Dict[str, Any]]] = None,
        return_code: Optional[int] = None,
        timed_out: bool = False,
    ):
        super().__init__(message)
        self.frames_metadata = frames_metadata or []
        self.return_code = return_code
        self.timed_out = timed_out


def _process_group_options() -> Dict[str, Any]:
    if platform.system() == "Windows":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def _terminate_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
    except OSError:
        if process.poll() is not None:
            return
        raise
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _run_frame_extraction(
    command: List[str],
    timeout_seconds: float,
    duration: Optional[float],
    progress_callback: Optional[Callable[[float], None]],
):
    stderr_tail = deque(maxlen=200)
    callback_errors = []
    kwargs = _process_group_options()
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE if progress_callback else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        **kwargs,
    )

    def drain_stderr():
        for line in process.stderr:
            stderr_tail.append(line)

    stderr_reader = threading.Thread(target=drain_stderr, daemon=True)
    stderr_reader.start()

    progress_reader = None
    if progress_callback:
        def drain_progress():
            for line in process.stdout:
                key, separator, value = line.strip().partition("=")
                if not separator or key != "out_time_us" or not duration or duration <= 0:
                    continue
                try:
                    elapsed_seconds = int(value) / 1_000_000
                except ValueError:
                    continue
                try:
                    progress_callback(max(0.0, min(1.0, elapsed_seconds / duration)))
                except BaseException as callback_error:
                    callback_errors.append(callback_error)

        progress_reader = threading.Thread(target=drain_progress, daemon=True)
        progress_reader.start()

    timed_out = False
    try:
        process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate_process(process)
    except BaseException:
        _terminate_process(process)
        raise
    finally:
        if process.poll() is None:
            _terminate_process(process)
        if progress_reader:
            progress_reader.join()
        stderr_reader.join()
        if process.stdout:
            process.stdout.close()
        if process.stderr:
            process.stderr.close()

    return (
        process.returncode,
        "".join(stderr_tail),
        timed_out,
        callback_errors[0] if callback_errors else None,
    )


def _discover_valid_frames(
    frame_dir: Path,
    interval_seconds: int,
) -> List[Dict[str, Any]]:
    frames_metadata = []
    for frame_file in sorted(frame_dir.glob("frame_*.jpg")):
        match = re.fullmatch(r"frame_(\d+)\.jpg", frame_file.name)
        if not match or frame_file.stat().st_size == 0:
            continue
        try:
            with Image.open(frame_file) as image:
                if image.format != "JPEG" or image.width <= 0 or image.height <= 0:
                    continue
                image.load()
        except (OSError, UnidentifiedImageError, ValueError):
            continue
        frame_index = int(match.group(1))
        timestamp = float((frame_index - 1) * interval_seconds)
        frames_metadata.append({
            "frame_index": frame_index,
            "timestamp": timestamp,
            "timestamp_formatted": format_seconds(timestamp),
            "filename": frame_file.name,
            "file_path": str(frame_file),
        })
    return frames_metadata


def _publish_frames(
    staged_frames: List[Dict[str, Any]],
    output_dir: Path,
) -> List[Dict[str, Any]]:
    published = []
    for frame in staged_frames:
        source = Path(frame["file_path"])
        destination = output_dir / frame["filename"]
        os.replace(source, destination)
        published.append({**frame, "file_path": str(destination)})
    return published


def split_audio_into_chunks(
    audio_path: Path,
    chunk_duration_sec: int = 300,
    output_dir: Path = None
) -> List[Dict[str, Any]]:
    """
    Splits audio into manageable chunks of chunk_duration_sec (Requirement 5).
    Streams chunks directly to disk without storing the full audio in RAM.
    Returns list of dicts: {'chunk_path': Path, 'start_offset': float, 'duration': float}.
    """
    if output_dir is None:
        output_dir = audio_path.parent / "audio_chunks"
    output_dir.mkdir(parents=True, exist_ok=True)

    total_duration = get_video_duration(audio_path)
    if total_duration is None or total_duration <= chunk_duration_sec:
        return [{
            "chunk_path": audio_path,
            "start_offset": 0.0,
            "duration": total_duration or 0.0
        }]

    ffmpeg_bin = get_ffmpeg_binary()
    chunks = []
    current_start = 0.0
    chunk_index = 0

    while current_start < total_duration:
        chunk_file = output_dir / f"chunk_{chunk_index:03d}.wav"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss", str(current_start),
            "-t", str(chunk_duration_sec),
            "-i", str(audio_path),
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(chunk_file)
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if chunk_file.exists() and chunk_file.stat().st_size > 0:
            actual_duration = min(float(chunk_duration_sec), total_duration - current_start)
            chunks.append({
                "chunk_path": chunk_file,
                "start_offset": current_start,
                "duration": actual_duration
            })
            chunk_index += 1
        current_start += chunk_duration_sec

    return chunks if chunks else [{
        "chunk_path": audio_path,
        "start_offset": 0.0,
        "duration": total_duration or 0.0
    }]

