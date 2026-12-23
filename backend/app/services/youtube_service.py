import contextlib
import os
import re
import logging
import tempfile
from typing import Optional, Dict, Any, List
from youtube_transcript_api import YouTubeTranscriptApi
import yt_dlp

from app.core.config import settings

logger = logging.getLogger(__name__)


def _is_valid_netscape_cookies(content: str) -> bool:
    """Validate that content looks like Netscape HTTP Cookie File format."""
    if not content:
        return False
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        return False
    if any(line.startswith(("# Netscape HTTP Cookie File", "# HTTP Cookie File")) for line in lines):
        return True
    # Also accept tab-separated Netscape cookie lines (7 fields)
    return any(not line.startswith("#") and len(line.split("\t")) == 7 for line in lines)


@contextlib.contextmanager
def _youtube_cookiefile():
    """Return a cookie file path for yt-dlp from YOUTUBE_COOKIES (path or raw Netscape text)."""
    cookies = (settings.YOUTUBE_COOKIES or "").strip()
    if not cookies:
        logger.debug("YOUTUBE_COOKIES not configured; proceeding without cookies.")
        yield None
        return

    if os.path.isfile(cookies):
        yield cookies
        return

    base_relative = settings.BASE_DIR / cookies
    if base_relative.is_file():
        yield str(base_relative)
        return

    if not _is_valid_netscape_cookies(cookies):
        logger.warning("YOUTUBE_COOKIES is not valid Netscape cookie content; ignoring.")
        yield None
        return

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write(cookies)
            tmp_path = tmp.name
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        yield tmp_path
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _classify_ytdlp_error(err_msg: str, context: str) -> Optional[str]:
    """Return a safe, user-friendly error message for known yt-dlp failures."""
    lower = err_msg.lower()
    if "no player url available" in lower:
        return f"{context}: YouTube player URL extraction failed. Ensure yt-dlp is up to date."
    if "not a bot" in lower or "sign in to confirm" in lower:
        return f"{context}: YouTube bot verification triggered. Refresh YOUTUBE_COOKIES."
    if "http error 403" in lower or "403 forbidden" in lower:
        return f"{context}: YouTube returned HTTP 403 Forbidden."
    if "cookie" in lower and ("invalid" in lower or "expired" in lower or "netscape" in lower):
        return f"{context}: YouTube cookies are invalid or expired."
    if "private video" in lower:
        return f"{context}: This YouTube video is private. Access is restricted."
    if "sign in to confirm your age" in lower or "login" in lower:
        return f"{context}: This YouTube video has age or login restrictions."
    if "video unavailable" in lower:
        return f"{context}: Video is unavailable or has been removed."
    if "requested format is not available" in lower or "no video formats" in lower or "no audio formats" in lower:
        return f"{context}: No compatible media format available."
    if "timed out" in lower or "timeout" in lower:
        return f"{context}: Network timeout while contacting YouTube."
    if "ffmpeg" in lower or "ffprobe" in lower:
        return f"{context}: FFmpeg processing failed."
    if "drm" in lower:
        return f"{context}: Video is DRM-protected and cannot be accessed."
    return None

def extract_youtube_video_id(url: str) -> Optional[str]:
    """
    Extracts 11-character YouTube video ID from various standard YouTube URL formats.
    Supported formats:
    - https://www.youtube.com/watch?v=VIDEO_ID
    - https://youtu.be/VIDEO_ID
    - https://www.youtube.com/embed/VIDEO_ID
    - https://www.youtube.com/v/VIDEO_ID
    - https://www.youtube.com/shorts/VIDEO_ID
    - VIDEO_ID directly (if 11 alphanumeric characters)
    """
    if not url:
        return None
    url = url.strip()
    
    # Direct 11-character ID
    if re.fullmatch(r'[a-zA-Z0-9_-]{11}', url):
        return url

    patterns = [
        r'(?:v=|\/vi\/|youtu\.be\/|\/v\/|\/embed\/|\/shorts\/|\/live\/)([a-zA-Z0-9_-]{11})',
        r'[\?&]v=([a-zA-Z0-9_-]{11})'
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
            
    return None


def fetch_youtube_metadata(url: str) -> Dict[str, Any]:
    """
    Retrieves public metadata (title, duration, thumbnail) via yt-dlp without downloading.
    Handles private/inaccessible videos with clear error messages.
    """
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'extract_flat': False,
    }
    try:
        with _youtube_cookiefile() as cookiefile:
            if cookiefile:
                ydl_opts['cookiefile'] = cookiefile
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                return {
                    "title": info.get("title") or "YouTube Lecture",
                    "duration": float(info.get("duration") or 0.0),
                    "thumbnail": info.get("thumbnail"),
                    "uploader": info.get("uploader"),
                    "is_live": info.get("is_live", False)
                }
    except Exception as e:
        err_msg = str(e)
        logger.warning(f"yt-dlp metadata extraction error for {url}: {err_msg}")
        # Clean up known yt-dlp errors for user readability
        if "Private video" in err_msg:
            raise ValueError("This YouTube video is private. Access is restricted.")
        elif "Sign in to confirm your age" in err_msg or "login" in err_msg.lower():
            raise ValueError("This YouTube video has age or login restrictions.")
        elif "Video unavailable" in err_msg:
            raise ValueError("This YouTube video is unavailable or does not exist.")
        elif "DRM" in err_msg:
            raise ValueError("This video is DRM-protected and cannot be accessed.")
        raise ValueError(f"Could not retrieve video information: {err_msg[:120]}")


def fetch_youtube_captions(video_id: str) -> Optional[List[Dict[str, Any]]]:
    """
    Attempts to extract official human or auto-generated captions via youtube-transcript-api.
    Returns structured list of segments: start_time, end_time, text, segment_id, source_type='youtube_captions'.
    """
    try:
        ytt = YouTubeTranscriptApi()
        transcript_list = ytt.list(video_id)
        
        # Priority 1: Manually created English or native transcript
        selected_transcript = None
        try:
            selected_transcript = transcript_list.find_manually_created_transcript(['en', 'en-US', 'en-GB'])
        except Exception:
            pass

        # Priority 2: Auto-generated English transcript
        if not selected_transcript:
            try:
                selected_transcript = transcript_list.find_generated_transcript(['en', 'en-US', 'en-GB'])
            except Exception:
                pass

        # Priority 3: Any available transcript (first available)
        if not selected_transcript:
            for t in transcript_list:
                selected_transcript = t
                break

        if not selected_transcript:
            logger.info(f"No caption track found for YouTube video {video_id}")
            return None

        raw_snippets = selected_transcript.fetch()
        if not raw_snippets:
            return None

        # Format into clean chronological segments
        segments = []
        for idx, item in enumerate(raw_snippets, start=100):
            # item can be dict or FetchedTranscriptSnippet
            text = getattr(item, 'text', None) if not isinstance(item, dict) else item.get('text')
            start = getattr(item, 'start', None) if not isinstance(item, dict) else item.get('start')
            dur = getattr(item, 'duration', None) if not isinstance(item, dict) else item.get('duration')
            
            clean_text = str(text or "").strip()
            if not clean_text:
                continue
                
            start_f = round(float(start or 0.0), 2)
            dur_f = float(dur or 3.0)
            end_f = round(start_f + max(1.0, dur_f), 2)
            
            segments.append({
                "segment_id": f"#{idx}",
                "start_time": start_f,
                "end_time": end_f,
                "text": clean_text,
                "source_type": "youtube_captions"
            })

        logger.info(f"Successfully extracted {len(segments)} caption segments for YouTube video {video_id}")
        return segments if segments else None

    except Exception as e:
        logger.info(f"youtube-transcript-api check for {video_id}: {e}")
        return None


def download_youtube_audio(url: str, output_path: str) -> bool:
    """
    Fallback when captions are unavailable: downloads audio stream only via yt-dlp
    respecting legal access controls and content restrictions.
    """
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': output_path,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'wav',
            'preferredquality': '192',
        }],
        'quiet': True,
        'no_warnings': True,
    }
    try:
        with _youtube_cookiefile() as cookiefile:
            if cookiefile:
                ydl_opts['cookiefile'] = cookiefile
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
                if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                    return True
                wav_path = f"{output_path}.wav"
                if os.path.exists(wav_path) and os.path.getsize(wav_path) > 0:
                    return True
                logger.warning(f"yt-dlp audio download produced empty or missing file for {url}")
                return False
    except Exception as e:
        err_msg = str(e)
        logger.warning(f"yt-dlp audio download failed for {url}: {err_msg}")
        friendly = _classify_ytdlp_error(err_msg, "Audio download failed")
        if friendly and ("private" in friendly.lower() or "login" in friendly.lower()):
            raise ValueError(friendly)
        return False


def download_youtube_video(url: str, output_path: str) -> bool:
    """
    Downloads lightweight video stream for frame extraction via yt-dlp,
    respecting legal access controls, DRM, and content restrictions.
    Picks a low-bandwidth video stream (e.g. 240p/360p or worst available) to remain fast
    and lightweight on RAM and disk.
    """
    ydl_opts = {
        'format': 'bestvideo[height<=360][ext=mp4]/bestvideo[height<=360]/worstvideo[ext=mp4]/worstvideo/worst',
        'outtmpl': output_path,
        'quiet': True,
        'no_warnings': True,
        'socket_timeout': 30,
    }
    try:
        with _youtube_cookiefile() as cookiefile:
            if cookiefile:
                ydl_opts['cookiefile'] = cookiefile
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
                if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                    return True
                logger.warning(f"yt-dlp video download produced empty or missing file for {url}")
                return False
    except Exception as e:
        err_msg = str(e)
        logger.warning(f"yt-dlp video download failed for {url}: {err_msg}")
        friendly = _classify_ytdlp_error(err_msg, "Frame video download failed")
        if friendly and any(k in friendly.lower() for k in ("private", "login", "unavailable", "drm")):
            raise ValueError(friendly)
        return False
