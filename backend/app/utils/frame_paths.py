from pathlib import Path
from typing import Optional

from app.core.config import settings


def resolve_frame_image_path(
    file_path: Optional[str],
    filename: Optional[str],
    video_id: int,
    owner_user_id: Optional[int],
) -> Optional[Path]:
    frames_root = Path(settings.FRAMES_DIR).resolve()
    candidates = []

    if file_path:
        stored_path = Path(file_path)
        if stored_path.is_absolute():
            candidates.append(stored_path)
        else:
            candidates.extend(
                [
                    Path(settings.BASE_DIR) / stored_path,
                    frames_root / stored_path,
                ]
            )

    if filename:
        owner_folder = str(owner_user_id) if owner_user_id else "global"
        candidates.append(frames_root / owner_folder / str(video_id) / filename)

    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_relative_to(frames_root) and resolved.is_file():
            return resolved
    return None
