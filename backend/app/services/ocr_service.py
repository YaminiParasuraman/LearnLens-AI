import os
import re
import logging
import unicodedata
from pathlib import Path
from typing import Optional, List, Dict, Any, Union

logger = logging.getLogger(__name__)

# Locate tessdata directory
TESSDATA_DEFAULT = Path(__file__).resolve().parent.parent.parent / "data" / "tessdata"


def clean_ocr_text(raw_text: str) -> Optional[str]:
    """
    Cleans, deduplicates, and filters raw OCR output:
    1. Normalizes whitespace and line breaks.
    2. Strips random OCR artifacts, single isolated symbols, or noise.
    3. Deduplicates consecutive identical lines.
    4. Returns None if no meaningful alphanumeric content exists.
    """
    if not raw_text:
        return None

    # Normalize unicode
    text = unicodedata.normalize("NFKC", raw_text)

    # Process line by line
    cleaned_lines = []
    seen_lines = set()

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue

        # Check if line contains meaningful alphanumeric text (at least 2 letters/digits)
        alnum_count = len(re.findall(r'[a-zA-Z0-9]', line))
        if alnum_count < 2:
            continue

        # Normalize spaces within line
        line = re.sub(r'\s+', ' ', line)
        line_lower = line.lower()

        # Remove duplicate identical lines within the same frame
        if line_lower in seen_lines:
            continue

        seen_lines.add(line_lower)
        cleaned_lines.append(line)

    if not cleaned_lines:
        return None

    cleaned_result = "\n".join(cleaned_lines).strip()
    return cleaned_result if len(cleaned_result) >= 3 else None


class TesseractOCRService:
    """
    Lightweight, in-memory Tesseract OCR Service using tesserocr C++ bindings.
    - Zero local PyTorch or large vision model overhead (~15 MB RAM).
    - Uses tessdata_fast English model.
    - Preserves original frame images untouched.
    """

    def __init__(self, tessdata_dir: Optional[Path] = None):
        self.tessdata_dir = tessdata_dir or TESSDATA_DEFAULT
        self._available = False
        self._init_engine()

    def _init_engine(self):
        try:
            import tesserocr
            tessdata_path = str(self.tessdata_dir)
            if not os.path.exists(tessdata_path) or not os.path.exists(os.path.join(tessdata_path, "eng.traineddata")):
                logger.warning(f"Tessdata not found at {tessdata_path}. OCR engine unavailable.")
                self._available = False
                return

            # Test API initialization
            with tesserocr.PyTessBaseAPI(path=tessdata_path, lang='eng') as api:
                self._available = True
                logger.info(f"Tesseract OCR initialized successfully with tessdata from: {tessdata_path}")
        except Exception as e:
            logger.warning(f"Could not initialize Tesseract OCR engine: {e}")
            self._available = False
        self._api = None
        self._api_lock = __import__("threading").Lock()

    @property
    def is_available(self) -> bool:
        return self._available

    def _get_api(self):
        """Reuse a single PyTessBaseAPI instance instead of re-initializing per frame."""
        if self._api is None:
            import tesserocr
            self._api = tesserocr.PyTessBaseAPI(path=str(self.tessdata_dir), lang='eng')
        return self._api

    def extract_text_from_frame(self, frame_path: Union[Path, str]) -> Optional[str]:
        """
        Extracts visible text from a single video frame image.
        Skips blank/low-variance frames, caps oversized dimensions, and reuses
        a single PyTessBaseAPI instance for low-RAM efficiency.
        """
        path_obj = Path(frame_path)
        if not self._available or not path_obj.exists():
            return None

        try:
            from PIL import Image, ImageStat

            with Image.open(path_obj) as img:
                gray_img = img.convert('L')
                # Skip blank/solid-color frames with near-zero contrast
                if ImageStat.Stat(gray_img).stddev[0] < 8.0:
                    return None
                # Cap width at 960px to avoid excessive memory/CPU on large frames
                if gray_img.width > 960:
                    new_h = int(gray_img.height * (960 / gray_img.width))
                    gray_img = gray_img.resize((960, new_h))

                with self._api_lock:
                    api = self._get_api()
                    api.SetImage(gray_img)
                    raw_text = api.GetUTF8Text()
                return clean_ocr_text(raw_text)
        except Exception as e:
            logger.warning(f"Tesseract OCR extraction failed on {path_obj.name}: {e}")
            return None

    def process_frames_batch(self, frame_paths: List[Path]) -> List[Optional[str]]:
        """
        Extracts visible text from a list of frame images sequentially
        to keep memory usage strictly under 30 MB RAM.
        """
        results = []
        for p in frame_paths:
            results.append(self.extract_text_from_frame(p))
        return results


# Global singleton instance
ocr_service = TesseractOCRService()
