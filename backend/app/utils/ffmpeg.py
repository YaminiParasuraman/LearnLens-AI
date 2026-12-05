import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable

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
    Retrieves video duration by executing ffmpeg banner probe and parsing stderr.
    Works reliably without needing a separate ffprobe binary.
    """
    try:
        ffmpeg_bin = get_ffmpeg_binary()
        cmd = [ffmpeg_bin, "-i", str(video_path)]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        
        # Look for Duration: 00:01:23.45 in ffmpeg output
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr)
        if match:
            hours, minutes, seconds = match.groups()
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    except Exception as e:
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

    for existing_frame in output_dir.glob("frame_*.jpg"):
        existing_frame.unlink()

    frame_pattern = output_dir / "frame_%04d.jpg"
    vf_filter = f"fps=1/{interval_seconds},scale='min({max_width},iw)':-2"

    cmd = [
        ffmpeg_bin,
        "-y",
        *(["-progress", "pipe:1", "-nostats"] if progress_callback else []),
        "-i", str(video_path),
        "-vf", vf_filter,
        "-q:v", "3",            # clear JPEG frames at a practical file size
        str(frame_pattern)
    ]
    if progress_callback:
        duration = duration_seconds or get_video_duration(video_path)
        stderr_output = []
        with subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        ) as process:
            stderr_reader = threading.Thread(
                target=lambda: stderr_output.append(process.stderr.read()),
                daemon=True,
            )
            stderr_reader.start()
            try:
                for line in process.stdout:
                    key, separator, value = line.strip().partition("=")
                    if not separator:
                        continue
                    if key == "out_time_us" and duration and duration > 0:
                        try:
                            elapsed_seconds = int(value) / 1_000_000
                        except ValueError:
                            continue
                        progress_callback(max(0.0, min(1.0, elapsed_seconds / duration)))
                    elif key == "progress" and value == "end":
                        progress_callback(1.0)
                return_code = process.wait()
            except Exception:
                process.kill()
                process.wait()
                raise
            finally:
                stderr_reader.join()
        if return_code != 0:
            raise RuntimeError(f"FFmpeg frame extraction failed: {''.join(stderr_output)[-1000:]}")
    else:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode != 0:
            details = result.stderr.decode("utf-8", errors="replace")[-1000:]
            raise RuntimeError(f"FFmpeg frame extraction failed: {details}")

    extracted_files = sorted(output_dir.glob("frame_*.jpg"))
    if not extracted_files:
        raise RuntimeError("FFmpeg completed without extracting any video frames.")

    frames_metadata = []
    for idx, frame_file in enumerate(extracted_files):
        if frame_file.stat().st_size == 0:
            raise RuntimeError(f"FFmpeg created an empty frame image: {frame_file.name}")
        timestamp = float(idx * interval_seconds)
        frames_metadata.append({
            "frame_index": idx + 1,
            "timestamp": timestamp,
            "timestamp_formatted": format_seconds(timestamp),
            "filename": frame_file.name,
            "file_path": str(frame_file)
        })

    return frames_metadata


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

