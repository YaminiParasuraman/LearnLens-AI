import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional, List, Dict, Any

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


def _compute_tiny_thumb(image_path: Path):
    """Return a tiny 16x16 grayscale vector for lightweight near-duplicate detection (256 bytes)."""
    try:
        from PIL import Image
        with Image.open(image_path) as img:
            thumb = img.convert("L").resize((16, 16))
            return list(thumb.getdata())
    except Exception:
        return None


def _frame_similarity(v1: List[int], v2: List[int]) -> float:
    """Normalized L1 similarity in [0.0, 1.0] between two 16x16 grayscale thumbnails."""
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    diff = sum(abs(a - b) for a, b in zip(v1, v2))
    return 1.0 - (diff / (len(v1) * 255.0))


def extract_frames(
    video_path: Path,
    output_dir: Path,
    interval_seconds: Optional[int] = None,
    max_width: Optional[int] = None,
    dedup_threshold: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """
    Extracts one video frame every `interval_seconds` (default: 15s from settings).
    Resizes each frame to `max_width` (default: 640px) while preserving aspect ratio.
    Performs lightweight near-duplicate detection so static slides aren't duplicated,
    while preserving the exact timestamp of every kept frame.
    """
    from app.core.config import settings
    interval_seconds = max(1, interval_seconds if interval_seconds is not None else settings.FRAME_INTERVAL_SECONDS)
    max_width = max_width if max_width is not None else settings.FRAME_MAX_WIDTH
    dedup_threshold = dedup_threshold if dedup_threshold is not None else settings.FRAME_DEDUP_THRESHOLD

    ffmpeg_bin = get_ffmpeg_binary()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Frame extraction pattern
    frame_pattern = output_dir / "frame_%04d.jpg"
    
    # Filter: fps=1/interval_seconds, scale to min(max_width, input_width) keeping aspect ratio and even height
    vf_filter = f"fps=1/{interval_seconds},scale='min({max_width},iw)':-2"

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i", str(video_path),
        "-vf", vf_filter,
        "-q:v", "4",            # balanced quality & compact JPEG size
        str(frame_pattern)
    ]

    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    
    frames_metadata = []
    prev_thumb = None
    kept_idx = 0
    # Collect generated frames in sorted order
    extracted_files = sorted(output_dir.glob("frame_*.jpg"))
    for idx, frame_file in enumerate(extracted_files):
        timestamp = float(idx * interval_seconds)
        curr_thumb = _compute_tiny_thumb(frame_file)
        if prev_thumb is not None and curr_thumb is not None:
            if _frame_similarity(prev_thumb, curr_thumb) >= dedup_threshold:
                frame_file.unlink(missing_ok=True)
                continue

        prev_thumb = curr_thumb
        kept_idx += 1
        frames_metadata.append({
            "frame_index": kept_idx,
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

