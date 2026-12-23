import os
from unittest.mock import MagicMock, patch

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


def test_download_audio_and_video_receive_cookiefile(monkeypatch):
    monkeypatch.setattr(youtube_service.settings, "YOUTUBE_COOKIES", VALID_NETSCAPE_COOKIES)
    captured_opts = []

    class FakeYDL:
        def __init__(self, opts):
            captured_opts.append(dict(opts))
            assert os.path.isfile(opts["cookiefile"])

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def download(self, urls):
            return 0

    with patch.object(youtube_service.yt_dlp, "YoutubeDL", FakeYDL):
        assert youtube_service.download_youtube_audio("https://youtu.be/dQw4w9WgXcQ", "out.wav") is True
        assert youtube_service.download_youtube_video("https://youtu.be/dQw4w9WgXcQ", "out.mp4") is True

    assert len(captured_opts) == 2
    for opts in captured_opts:
        assert "cookiefile" in opts
        assert opts["extractor_args"] == {"youtube": {"player_client": ["web"]}}
        assert not os.path.exists(opts["cookiefile"])
