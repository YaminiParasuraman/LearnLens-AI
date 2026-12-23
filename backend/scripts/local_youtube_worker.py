import base64
import logging
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from dotenv import dotenv_values

# Ensure backend/ is on sys.path when run as `python scripts/local_youtube_worker.py`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.transcription_service import transcription_service  # noqa: E402
from app.services.youtube_service import (  # noqa: E402
    download_youtube_audio,
    download_youtube_video,
    extract_youtube_video_id,
    fetch_youtube_captions,
    fetch_youtube_metadata,
)
from app.utils.ffmpeg import extract_frames  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("local_youtube_worker")


def load_worker_config(env_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load worker configuration from .env.worker (falling back to process env)."""
    path = env_path or (BACKEND_DIR / ".env.worker")
    file_vals = dotenv_values(path) if path.is_file() else {}

    backend_url = (file_vals.get("RENDER_BACKEND_URL") or os.getenv("RENDER_BACKEND_URL") or "").strip().rstrip("/")
    token = (file_vals.get("WORKER_API_TOKEN") or os.getenv("WORKER_API_TOKEN") or "").strip()
    worker_id = (file_vals.get("WORKER_ID") or os.getenv("WORKER_ID") or socket.gethostname()).strip()
    poll_interval = int(file_vals.get("WORKER_POLL_INTERVAL_SECONDS") or os.getenv("WORKER_POLL_INTERVAL_SECONDS") or 10)

    if not backend_url or not token:
        raise RuntimeError("RENDER_BACKEND_URL and WORKER_API_TOKEN must be set in .env.worker or environment.")

    return {
        "backend_url": backend_url,
        "token": token,
        "worker_id": worker_id,
        "poll_interval": max(2, poll_interval),
    }


def _headers(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _start_heartbeat_thread(
    client: httpx.Client,
    backend_url: str,
    token: str,
    worker_id: str,
    job_id: int,
    stop_event: threading.Event,
    interval_seconds: int = 30,
) -> threading.Thread:
    def _loop():
        while not stop_event.wait(interval_seconds):
            try:
                client.post(
                    f"{backend_url}/api/worker/jobs/{job_id}/heartbeat",
                    json={"worker_id": worker_id},
                    headers=_headers(token),
                    timeout=15.0,
                )
            except Exception as exc:
                logger.warning(f"Heartbeat failed for job {job_id}: {exc}")

    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    return t


def process_job(client: httpx.Client, cfg: Dict[str, Any], job: Dict[str, Any]) -> None:
    """Process a single claimed YouTube job locally and report completion or failure."""
    job_id = job["job_id"]
    video_id = job["video_id"]
    source_url = job["source_url"]
    frame_interval = int(job.get("frame_interval") or 10)
    backend_url = cfg["backend_url"]
    token = cfg["token"]
    worker_id = cfg["worker_id"]

    stop_hb = threading.Event()
    hb_thread = _start_heartbeat_thread(client, backend_url, token, worker_id, job_id, stop_hb)
    temp_dir = tempfile.mkdtemp(prefix=f"yt_worker_{video_id}_")

    try:
        yt_id = extract_youtube_video_id(source_url)
        if not yt_id:
            raise ValueError("Invalid YouTube URL in job.")

        # 1. Metadata
        title = job.get("title")
        duration: Optional[float] = None
        try:
            meta = fetch_youtube_metadata(source_url)
            title = meta.get("title") or title
            duration = meta.get("duration")
        except Exception as exc:
            logger.warning(f"Metadata fetch failed for job {job_id}: {exc}")

        # 2. Captions first, then Faster-Whisper audio fallback
        segments: List[Dict[str, Any]] = fetch_youtube_captions(yt_id) or []
        transcript_source = "youtube_captions"

        if not segments:
            logger.info(f"Captions unavailable for {yt_id}; downloading audio for Faster-Whisper...")
            audio_tmpl = os.path.join(temp_dir, "audio.%(ext)s")
            if not download_youtube_audio(source_url, audio_tmpl):
                raise RuntimeError("Failed to download YouTube audio for transcription.")
            candidates = list(Path(temp_dir).glob("*.wav")) or list(Path(temp_dir).glob("audio.*"))
            if not candidates:
                raise RuntimeError("Downloaded audio file not found.")
            segments = transcription_service.transcribe_audio(
                audio_path=candidates[0],
                video_title=title or f"YouTube ({yt_id})",
                duration=duration or 60.0,
            ) or []
            for seg in segments:
                seg["source_type"] = "youtube_audio"
            transcript_source = "youtube_audio"

        if not segments:
            raise RuntimeError("No transcript segments could be extracted.")

        # 3. Video download & FFmpeg frame extraction
        frames_payload: List[Dict[str, Any]] = []
        video_path = Path(temp_dir) / "video.mp4"
        if download_youtube_video(source_url, str(video_path)):
            frames_dir = Path(temp_dir) / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            extracted = extract_frames(video_path, frames_dir, interval_seconds=frame_interval) or []
            for idx, frame_info in enumerate(extracted, start=1):
                fpath = frame_info["file_path"] if isinstance(frame_info, dict) else str(frame_info)
                ts = float(frame_info.get("timestamp_seconds", (idx - 1) * frame_interval)) if isinstance(frame_info, dict) else float((idx - 1) * frame_interval)
                if os.path.isfile(fpath):
                    with open(fpath, "rb") as f:
                        b64 = base64.b64encode(f.read()).decode("ascii")
                    frames_payload.append({
                        "frame_number": idx,
                        "timestamp_seconds": ts,
                        "filename": os.path.basename(fpath),
                        "image_base64": b64,
                    })

        # 4. Upload completion payload to Render
        resp = client.post(
            f"{backend_url}/api/worker/jobs/{job_id}/complete",
            json={
                "worker_id": worker_id,
                "title": title,
                "duration": duration,
                "transcript_source": transcript_source,
                "segments": segments,
                "frames": frames_payload,
            },
            headers=_headers(token),
            timeout=120.0,
        )
        resp.raise_for_status()
        logger.info(f"Completed job {job_id} (video {video_id}): {len(segments)} segments, {len(frames_payload)} frames.")

    except Exception as exc:
        logger.error(f"Job {job_id} failed: {exc}")
        try:
            client.post(
                f"{backend_url}/api/worker/jobs/{job_id}/fail",
                json={"worker_id": worker_id, "error_message": str(exc)[:2000]},
                headers=_headers(token),
                timeout=30.0,
            )
        except Exception as report_exc:
            logger.error(f"Failed to report failure for job {job_id}: {report_exc}")
    finally:
        stop_hb.set()
        hb_thread.join(timeout=2.0)
        shutil.rmtree(temp_dir, ignore_errors=True)


def run_worker_once(client: httpx.Client, cfg: Dict[str, Any]) -> bool:
    """Poll once for a queued job and process it if found. Returns True if a job was claimed."""
    resp = client.post(
        f"{cfg['backend_url']}/api/worker/jobs/claim",
        json={"worker_id": cfg["worker_id"]},
        headers=_headers(cfg["token"]),
        timeout=30.0,
    )
    resp.raise_for_status()
    job = resp.json().get("job")
    if not job:
        return False
    process_job(client, cfg, job)
    return True


def main():
    cfg = load_worker_config()
    logger.info(f"Starting local YouTube worker '{cfg['worker_id']}' -> {cfg['backend_url']}")
    with httpx.Client() as client:
        while True:
            try:
                claimed = run_worker_once(client, cfg)
                if not claimed:
                    time.sleep(cfg["poll_interval"])
            except KeyboardInterrupt:
                logger.info("Worker stopped by user.")
                break
            except Exception as exc:
                logger.warning(f"Polling error: {exc}")
                time.sleep(cfg["poll_interval"])


if __name__ == "__main__":
    main()
