import logging
import os
import threading
from pathlib import Path
from typing import List, Optional, Union

logger = logging.getLogger(__name__)

TESSDATA_DEFAULT = Path(__file__).resolve().parent.parent.parent / "data" / "tessdata"
SYSTEM_TESSDATA_CANDIDATES = (
    Path("/usr/share/tesseract-ocr/5/tessdata"),
    Path("/usr/share/tesseract-ocr/4.00/tessdata"),
    Path("/usr/share/tesseract-ocr/tessdata"),
)


def _resolve_tessdata_dir() -> Path:
    env_dir = os.environ.get("TESSDATA_PREFIX", "").strip()
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.append(TESSDATA_DEFAULT)
    candidates.extend(SYSTEM_TESSDATA_CANDIDATES)
    for candidate in candidates:
        if (candidate / "eng.traineddata").is_file():
            return candidate
    return TESSDATA_DEFAULT


class TesseractOCRService:
    """Tesseract OCR service that preserves the engine's detected text verbatim."""

    def __init__(self, tessdata_dir: Optional[Path] = None):
        self.tessdata_dir = tessdata_dir or _resolve_tessdata_dir()
        self._available = False
        self._initialized = False
        self._api = None
        self._api_lock = threading.Lock()

    def _init_engine(self):
        try:
            import tesserocr

            tessdata_path = str(self.tessdata_dir)
            if not os.path.exists(tessdata_path) or not os.path.exists(
                os.path.join(tessdata_path, "eng.traineddata")
            ):
                logger.warning(
                    "Tessdata not found at %s. OCR engine unavailable.",
                    tessdata_path,
                )
                return

            with tesserocr.PyTessBaseAPI(path=tessdata_path, lang="eng"):
                self._available = True
                logger.info(
                    "Tesseract OCR initialized successfully with tessdata from: %s",
                    tessdata_path,
                )
        except Exception:
            logger.exception("Could not initialize Tesseract OCR engine")

    @property
    def is_available(self) -> bool:
        if not self._initialized:
            with self._api_lock:
                if not self._initialized:
                    self._init_engine()
                    self._initialized = True
        return self._available

    def close(self):
        with self._api_lock:
            if self._api is not None:
                self._api.End()
                self._api = None

    def _get_api(self):
        if self._api is None:
            import tesserocr

            self._api = tesserocr.PyTessBaseAPI(
                path=str(self.tessdata_dir),
                lang="eng",
            )
        return self._api

    @staticmethod
    def _preprocess_image(image):
        from PIL import Image, ImageEnhance, ImageFilter, ImageOps

        gray_image = image.convert("L")
        if gray_image.getextrema()[0] == gray_image.getextrema()[1]:
            return None

        gray_image = ImageOps.autocontrast(gray_image, cutoff=1)

        target_width = min(max(gray_image.width, 1600), 2400)
        if target_width != gray_image.width:
            target_height = max(
                1,
                round(gray_image.height * target_width / gray_image.width),
            )
            gray_image = gray_image.resize(
                (target_width, target_height),
                Image.Resampling.LANCZOS,
            )

        gray_image = ImageEnhance.Contrast(gray_image).enhance(1.1)
        return gray_image.filter(
            ImageFilter.UnsharpMask(radius=1, percent=130, threshold=3)
        )

    def extract_text_from_frame(
        self,
        frame_path: Union[Path, str],
        raise_errors: bool = False,
    ) -> Optional[str]:
        """OCR the whole frame using an in-memory working copy; never alter its source."""
        path_obj = Path(frame_path)
        if not self.is_available or not path_obj.is_file():
            return None

        try:
            from PIL import Image
            import tesserocr

            with Image.open(path_obj) as source_image:
                ocr_image = self._preprocess_image(source_image)
            if ocr_image is None:
                return None

            with self._api_lock:
                api = self._get_api()
                api.SetVariable("preserve_interword_spaces", "1")
                api.SetPageSegMode(tesserocr.PSM.AUTO)
                api.SetImage(ocr_image)
                raw_text = api.GetUTF8Text() or ""
                confidence = api.MeanTextConf()

                if confidence < 85:
                    api.SetPageSegMode(tesserocr.PSM.SINGLE_BLOCK)
                    api.SetImage(ocr_image)
                    alternate_text = api.GetUTF8Text() or ""
                    alternate_confidence = api.MeanTextConf()
                    if (
                        alternate_text.strip()
                        and alternate_confidence >= confidence + 5
                    ):
                        raw_text = alternate_text
                        confidence = alternate_confidence

            if confidence < 50 and raw_text.strip():
                logger.debug(
                    "Low-confidence OCR (%s/100) for frame %s; retaining raw engine text.",
                    confidence,
                    path_obj.name,
                )

            # Do not normalize, deduplicate, filter, or rewrite OCR output.
            return raw_text if raw_text.strip() else None
        except Exception:
            logger.exception("Tesseract OCR extraction failed on %s", path_obj.name)
            if raise_errors:
                raise
            return None

    def process_frames_batch(self, frame_paths: List[Path]) -> List[Optional[str]]:
        return [self.extract_text_from_frame(path) for path in frame_paths]


ocr_service = TesseractOCRService()
