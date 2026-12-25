import os
from unittest.mock import patch

from app.services import youtube_service


VALID_NETSCAPE_COOKIES = (
    "# Netscape HTTP Cookie File\n"
    ".youtube.com\tTRUE\t/\tTRUE\t1893456000\tVISITOR_INFO1_LIVE\tabc123\n"
)


def test_youtube_cookiefile_creates_and_cleans_up_temp_file(monkeypatch):
    monkeypatch.setattr(youtube_service.settings, "YOUTUBE_COOKIES", VALID_NETSCAPE_COOKIES)
    created_path = None

    with youtube_service._youtube_cookiefile() as cookiefile:
        assert cookiefile is not None
        assert os.path.isfile(cookiefile)
        created_path = cookiefile
        with open(cookiefile, "r", encoding="utf-8") as f:
            assert "VISITOR_INFO1_LIVE" in f.read()

    assert created_path is not None
    assert not os.path.exists(created_path)


def test_youtube_cookiefile_cleans_up_on_exception(monkeypatch):
    monkeypatch.setattr(youtube_service.settings, "YOUTUBE_COOKIES", VALID_NETSCAPE_COOKIES)
    created_path = None

    try:
        with youtube_service._youtube_cookiefile() as cookiefile:
            created_path = cookiefile
            assert os.path.isfile(created_path)
            raise RuntimeError("simulated download failure")
    except RuntimeError:
        pass

    assert created_path is not None
    assert not os.path.exists(created_path)


def test_youtube_cookiefile_missing_returns_none(monkeypatch):
    monkeypatch.setattr(youtube_service.settings, "YOUTUBE_COOKIES", "")
    with youtube_service._youtube_cookiefile() as cookiefile:
        assert cookiefile is None


def test_youtube_cookiefile_invalid_format_ignored(monkeypatch):
    monkeypatch.setattr(youtube_service.settings, "YOUTUBE_COOKIES", "not_a_valid_cookie_file")
    with youtube_service._youtube_cookiefile() as cookiefile:
        assert cookiefile is None


def test_metadata_audio_and_video_use_cookies_without_forced_player_client(monkeypatch, tmp_path):
    monkeypatch.setattr(youtube_service.settings, "YOUTUBE_COOKIES", VALID_NETSCAPE_COOKIES)
    captured_opts = []

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts
            captured_opts.append(dict(opts))
            assert os.path.isfile(opts["cookiefile"])

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            return {"title": "Test Video", "duration": 10.0}

        def download(self, urls):
            outtmpl = self.opts["outtmpl"]
            with open(outtmpl, "wb") as f:
                f.write(b"fake-media-bytes")
            return 0

    audio_out = str(tmp_path / "audio.wav")
    video_out = str(tmp_path / "video.mp4")

    with patch.object(youtube_service.yt_dlp, "YoutubeDL", FakeYDL):
        meta = youtube_service.fetch_youtube_metadata("https://youtu.be/dQw4w9WgXcQ")
        assert meta["title"] == "Test Video"
        assert youtube_service.download_youtube_audio("https://youtu.be/dQw4w9WgXcQ", audio_out) is True
        assert youtube_service.download_youtube_video("https://youtu.be/dQw4w9WgXcQ", video_out) is True

    assert len(captured_opts) == 3
    for opts in captured_opts:
        assert "cookiefile" in opts
        assert "extractor_args" not in opts
        assert not os.path.exists(opts["cookiefile"])


def test_empty_or_missing_downloads_are_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(youtube_service.settings, "YOUTUBE_COOKIES", "")

    class EmptyYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def download(self, urls):
            # Create an empty 0-byte file
            with open(self.opts["outtmpl"], "wb"):
                pass
            return 0

    audio_out = str(tmp_path / "empty.wav")
    video_out = str(tmp_path / "empty.mp4")

    with patch.object(youtube_service.yt_dlp, "YoutubeDL", EmptyYDL):
        assert youtube_service.download_youtube_audio("https://youtu.be/dQw4w9WgXcQ", audio_out) is False
        assert youtube_service.download_youtube_video("https://youtu.be/dQw4w9WgXcQ", video_out) is False


def test_classify_ytdlp_error():
    assert "player URL" in youtube_service._classify_ytdlp_error("ERROR: No player URL available", "Audio")
    assert "bot verification" in youtube_service._classify_ytdlp_error("Sign in to confirm you're not a bot", "Audio")
    assert "403 Forbidden" in youtube_service._classify_ytdlp_error("HTTP Error 403: Forbidden", "Video")
    assert "cookies" in youtube_service._classify_ytdlp_error("cookie file is invalid", "Audio").lower()
    assert "FFmpeg" in youtube_service._classify_ytdlp_error("ffmpeg exited with code 1", "Audio")
    assert "timeout" in youtube_service._classify_ytdlp_error("The read operation timed out", "Video").lower()


def test_fetch_youtube_captions_success():
    class FakeSnippet:
        def __init__(self, text, start, duration):
            self.text = text
            self.start = start
            self.duration = duration

    class FakeYTT:
        def fetch(self, video_id, languages=None):
            assert video_id == "dQw4w9WgXcQ"
            assert languages == ["en"]
            return [FakeSnippet("Hello world", 0.5, 2.5)]

    with patch.object(youtube_service, "YouTubeTranscriptApi", return_value=FakeYTT()):
        segments = youtube_service.fetch_youtube_captions("dQw4w9WgXcQ")

    assert segments is not None
    assert len(segments) == 1
    assert segments[0]["text"] == "Hello world"
    assert segments[0]["start_time"] == 0.5
    assert segments[0]["end_time"] == 3.0
    assert segments[0]["source_type"] == "youtube_captions"


def test_fetch_youtube_captions_unavailable_returns_none():
    class FakeYTT:
        def fetch(self, video_id, languages=None):
            raise RuntimeError("TranscriptsDisabled")

    with patch.object(youtube_service, "YouTubeTranscriptApi", return_value=FakeYTT()):
        assert youtube_service.fetch_youtube_captions("dQw4w9WgXcQ") is None


def test_fetch_youtube_captions_logs_blocked_and_disabled(caplog):
    class RequestBlocked(Exception):
        pass

    class TranscriptsDisabled(Exception):
        pass

    class BlockedYTT:
        def fetch(self, video_id, languages=None):
            raise RequestBlocked("YouTube is blocking requests from your IP")

    class DisabledYTT:
        def fetch(self, video_id, languages=None):
            raise TranscriptsDisabled("Subtitles are disabled")

    with caplog.at_level("INFO"):
        with patch.object(youtube_service, "YouTubeTranscriptApi", return_value=BlockedYTT()):
            assert youtube_service.fetch_youtube_captions("Js05B8Z1ivE") is None
        with patch.object(youtube_service, "YouTubeTranscriptApi", return_value=DisabledYTT()):
            assert youtube_service.fetch_youtube_captions("Js05B8Z1ivE") is None

    assert "YouTube blocked transcript API request for Js05B8Z1ivE" in caplog.text
    assert "Captions unavailable or disabled for YouTube video Js05B8Z1ivE" in caplog.text
