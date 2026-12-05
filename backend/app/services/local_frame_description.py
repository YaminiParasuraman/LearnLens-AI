import re
from pathlib import Path
from typing import Optional

from app.services.study_frame_filter import _has_substantive_ocr


def describe_educational_frame(
    image_path: Path,
    ocr_text: Optional[str],
) -> Optional[str]:
    """Create a factual local description from OCR; do not infer unseen image content."""
    if not image_path.is_file():
        return None

    text = re.sub(r"\s+", " ", (ocr_text or "")).strip()
    if not _has_substantive_ocr(text):
        return None
    return f"Educational slide text: {text[:4000]}"
