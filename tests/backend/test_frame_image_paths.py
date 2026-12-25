import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException

from app.api.endpoints import _resolve_frame_image_path, get_frame_image


class FrameImagePathTests(unittest.TestCase):
    def test_relative_frame_path_resolves_within_frame_storage(self):
        with tempfile.TemporaryDirectory(prefix="frame-image-path-test-") as temp_dir:
            frames_root = Path(temp_dir) / "frames"
            image_path = frames_root / "1" / "77" / "frame_0001.jpg"
            image_path.parent.mkdir(parents=True)
            image_path.write_bytes(b"frame")
            frame = SimpleNamespace(
                file_path=str(Path("1") / "77" / image_path.name),
                filename=image_path.name,
            )
            video = SimpleNamespace(id=77, owner_user_id=1)

            with patch("app.api.v1.endpoints.videos.settings.FRAMES_DIR", str(frames_root)):
                resolved = _resolve_frame_image_path(frame, video)

            self.assertEqual(resolved, image_path.resolve())

    def test_path_outside_frame_storage_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="frame-image-path-test-") as temp_dir:
            base = Path(temp_dir)
            frames_root = base / "frames"
            outside_image = base / "outside.jpg"
            outside_image.write_bytes(b"not an allowed frame path")
            frame = SimpleNamespace(
                file_path=str(outside_image),
                filename="missing.jpg",
            )
            video = SimpleNamespace(id=77, owner_user_id=1)

            with patch("app.api.v1.endpoints.videos.settings.FRAMES_DIR", str(frames_root)):
                resolved = _resolve_frame_image_path(frame, video)

            self.assertIsNone(resolved)

    def test_frame_from_another_video_remains_a_real_404(self):
        requested_video = SimpleNamespace(id=77)
        actual_frame = SimpleNamespace(video_id=80)
        matching_query = patch_query(None)
        frame_id_query = patch_query(actual_frame)
        db = SimpleNamespace(query=Mock(side_effect=[matching_query, frame_id_query]))

        with (
            patch(
                "app.api.v1.endpoints.videos.get_user_video_or_404",
                return_value=requested_video,
            ),
            self.assertLogs("app.api.endpoints", level="WARNING") as logs,
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    get_frame_image(
                        video_id=77,
                        frame_id=789,
                        current_user=SimpleNamespace(id=1),
                        db=db,
                    )
                )

        self.assertEqual(error.exception.status_code, 404)
        self.assertIn("actual_video_id=80", "\n".join(logs.output))


def patch_query(result):
    query = Mock()
    query.filter.return_value.first.return_value = result
    return query


if __name__ == "__main__":
    unittest.main()
