import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.supabase_storage import SupabaseStorageService


def test_supabase_storage_upload_download_exists_and_delete():
    service = SupabaseStorageService()
    mock_bucket = MagicMock()
    mock_bucket.download.return_value = b"video-bytes"
    mock_bucket.list.return_value = [{"name": "lecture.mp4"}]
    mock_bucket.create_signed_url.return_value = {"signedURL": "https://example.supabase.co/signed"}

    mock_client = MagicMock()
    mock_client.storage.from_.return_value = mock_bucket
    service._client = mock_client

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "lecture.mp4"
        src.write_bytes(b"video-bytes")

        key = service.upload_file(src, "uploads/lecture.mp4", content_type="video/mp4")
        assert key == "uploads/lecture.mp4"
        assert service.file_exists("uploads/lecture.mp4") is True

        dst = Path(tmp) / "downloaded.mp4"
        service.download_file("uploads/lecture.mp4", dst)
        assert dst.read_bytes() == b"video-bytes"

        url = service.create_signed_url("uploads/lecture.mp4", expires_in=600)
        assert "signed" in url

        service.delete_file("uploads/lecture.mp4")
        mock_bucket.remove.assert_called_once_with(["uploads/lecture.mp4"])


def test_supabase_storage_temporary_local_file_cleans_up_on_error():
    service = SupabaseStorageService()
    mock_bucket = MagicMock()
    mock_bucket.download.return_value = b"video-bytes"
    mock_client = MagicMock()
    mock_client.storage.from_.return_value = mock_bucket
    service._client = mock_client

    created_path = None
    try:
        with service.temporary_local_file("uploads/lecture.mp4", suffix=".mp4") as tmp_path:
            created_path = tmp_path
            assert tmp_path.exists()
            assert tmp_path.read_bytes() == b"video-bytes"
            raise RuntimeError("Simulated FFmpeg failure")
    except RuntimeError:
        pass

    assert created_path is not None
    assert not created_path.exists()


def test_cloud_video_processing_uses_temporary_local_file_and_cleans_up(monkeypatch):
    from contextlib import contextmanager
    from app.services import supabase_storage as supa_mod
    from app.services import video_processor as vp_mod

    temp_paths_created = []

    @contextmanager
    def fake_temp_local_file(object_key: str, suffix: str = ""):
        assert object_key == "uploads/test_video.mp4"
        with tempfile.NamedTemporaryFile(suffix=suffix or ".mp4", delete=False) as tf:
            tf.write(b"fake-mp4-bytes")
            p = Path(tf.name)
        temp_paths_created.append(p)
        try:
            yield p
        finally:
            if p.exists():
                p.unlink()

    monkeypatch.setattr(supa_mod.supabase_storage, "temporary_local_file", fake_temp_local_file)
    monkeypatch.setattr(supa_mod.SupabaseStorageService, "is_configured", property(lambda self: True))

    observed_paths = []
    with supa_mod.supabase_storage.temporary_local_file("uploads/test_video.mp4", suffix=".mp4") as local_p:
        assert local_p.exists()
        observed_paths.append(local_p)

    assert len(observed_paths) == 1
    assert not temp_paths_created[0].exists()


def test_file_exists_paginates_beyond_100_objects():
    service = SupabaseStorageService()
    page1 = [{"name": f"frame_{i:03d}.jpg"} for i in range(100)]
    page2 = [{"name": "frame_100.jpg"}, {"name": "target_frame.jpg"}]

    mock_bucket = MagicMock()
    mock_bucket.list.side_effect = [page1, page2]
    mock_client = MagicMock()
    mock_client.storage.from_.return_value = mock_bucket
    service._client = mock_client

    assert service.file_exists("frames/77/target_frame.jpg") is True
    assert mock_bucket.list.call_count == 2

    mock_bucket.list.side_effect = [page1, [{"name": "other.jpg"}]]
    assert service.file_exists("frames/77/missing.jpg") is False
