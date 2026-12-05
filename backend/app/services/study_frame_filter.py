import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageFilter, ImageOps, ImageStat


_GENERIC_DESCRIPTIONS = {
    "no desc",
    "no description",
    "none",
    "lecture slide demonstrating concepts related to this topic.",
}
_TALKING_HEAD_VISUAL = re.compile(
    r"\b(?:talking.?head|webcam|person speaking to (?:the )?camera|"
    r"teacher (?:is )?(?:speaking|talking) to (?:the )?camera|"
    r"classroom recording|speaker only)\b",
    re.IGNORECASE,
)
_LOW_VALUE_VISUAL = re.compile(
    r"\b(?:empty|blank|transition|decorative|background image|no useful content)\b",
    re.IGNORECASE,
)
_TECHNICAL_VISUAL = re.compile(
    r"\b(?:diagram|flowchart|architecture|workflow|data.?flow|process diagram|"
    r"structure diagram|schematic|graph|chart|equation|formula|code|program|"
    r"algorithm|table|plot|technical illustration)\b",
    re.IGNORECASE,
)
_STRONG_EDUCATIONAL_VISUAL = re.compile(
    r"\b(?:flowchart|system architecture|architecture diagram|network diagram|"
    r"uml diagram|data structure|algorithm diagram|algorithm flow|"
    r"mathematical diagram|technical block diagram|block diagram|"
    r"diagram|flow chart|state diagram|entity.?relationship|"
    r"er diagram|sequence diagram|class diagram|workflow diagram|"
    r"circuit diagram|dependency graph|directed graph|chart|graph|"
    r"equation|formula|comparison table|data table|programming code|code block)\b",
    re.IGNORECASE,
)
_PERSON_OR_CLASSROOM_VISUAL = re.compile(
    r"\b(?:teacher|instructor|person|speaker|presenter|standing|"
    r"talking.?head|webcam|whiteboard|blackboard|classroom)\b",
    re.IGNORECASE,
)
_TITLE_ONLY_OCR = re.compile(
    r"(?i)^\s*(?:introduction|overview|chapter|module|lecture|welcome|"
    r"thank you|questions?|conclusion|summary|topic|today(?:'s)? topic)\b"
)
_TECHNICAL_OCR = re.compile(
    r"(?:[=<>≤≥±√∑∫→←⇒⇐←→⟶⟵αβγδεζηθικλμνξοπρστυφχψω]|"
    r"\b(?:def|class|function|return|algorithm|process|input|output|"
    r"node|edge|layer|array|stack|queue|tree|graph|table|variable|"
    r"loop|condition|inheritance|interface|database|server|client|"
    r"architecture|workflow|formula|equation)\b)",
    re.IGNORECASE,
)
_FORMULA_OR_CODE = re.compile(
    r"(?:[=<>≤≥±√∑∫^_]|(?:\b(?:def|class|function|return|for|while|if|else|"
    r"import|SELECT|FROM)\b)|\b\d+\s*[+\-*/=]\s*\d+)",
    re.IGNORECASE,
)


def _normalized_text(value: Optional[str]) -> str:
    return re.sub(r"\W+", " ", (value or "").casefold()).strip()


def _has_substantive_ocr(value: str) -> bool:
    text = value.strip()
    words = re.findall(r"\b[\w]+\b", text)
    if _TITLE_ONLY_OCR.match(text) and len(words) <= 12:
        return False
    if _FORMULA_OR_CODE.search(text) or _TECHNICAL_OCR.search(text):
        return len(words) >= 2
    return len(text) >= 40 and len(words) >= 8


def _ocr_is_heading_only(value: str) -> bool:
    text = value.strip()
    if not text:
        return True
    words = re.findall(r"\b[\w]+\b", text)
    if _TITLE_ONLY_OCR.match(text):
        return True
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) <= 3 and len(words) <= 12:
        return not bool(_FORMULA_OR_CODE.search(text) or _TECHNICAL_OCR.search(text))
    return False


def _is_educational_frame(frame: Dict[str, Any]) -> bool:
    description = (frame.get("visual_description") or "").strip()
    ocr_text = (frame.get("ocr_text") or "").strip()
    if description.casefold() in _GENERIC_DESCRIPTIONS:
        description = ""

    strong_visual = bool(_STRONG_EDUCATIONAL_VISUAL.search(description))
    person_only = bool(_PERSON_OR_CLASSROOM_VISUAL.search(description))
    technical_ocr = _has_substantive_ocr(ocr_text)
    heading_only = _ocr_is_heading_only(ocr_text)

    if heading_only and not strong_visual:
        return False
    if _LOW_VALUE_VISUAL.search(description):
        return bool(
            strong_visual
            or (technical_ocr and not heading_only)
        )
    if strong_visual:
        return True
    if _TALKING_HEAD_VISUAL.search(description):
        return False
    if person_only:
        return bool(strong_visual or (technical_ocr and not heading_only))
    return bool(technical_ocr and not heading_only)


def _is_near_duplicate(frame: Dict[str, Any], selected: List[Dict[str, Any]]) -> bool:
    frame_text = _normalized_text(
        f"{frame.get('ocr_text') or ''} {frame.get('visual_description') or ''}"
    )
    if len(frame_text) < 24:
        return False

    for existing in selected:
        existing_text = _normalized_text(
            f"{existing.get('ocr_text') or ''} "
            f"{existing.get('visual_description') or ''}"
        )
        if len(existing_text) < 24:
            continue
        if SequenceMatcher(None, frame_text, existing_text).ratio() >= 0.9:
            return True
    return False


def _image_quality_signals(frame: Dict[str, Any]) -> Tuple[bool, Optional[int]]:
    image_path = frame.get("file_path")
    if not image_path or not Path(image_path).is_file():
        return False, None
    try:
        with Image.open(image_path) as source:
            image = ImageOps.grayscale(source)
            image.thumbnail((640, 360))
            edges = image.filter(ImageFilter.FIND_EDGES)
            if edges.width > 10 and edges.height > 10:
                edges = edges.crop((4, 4, edges.width - 4, edges.height - 4))
            edge_variance = ImageStat.Stat(edges).var[0]

            small = ImageOps.fit(image, (9, 8))
            pixels = list(small.tobytes())
        difference_hash = 0
        for row in range(8):
            for column in range(8):
                difference_hash = (difference_hash << 1) | int(
                    pixels[row * 9 + column] > pixels[row * 9 + column + 1]
                )
        return edge_variance < 2.25, difference_hash
    except OSError:
        return False, None


def _hash_is_duplicate(
    frame: Dict[str, Any],
    difference_hash: Optional[int],
    selected_frames: List[Dict[str, Any]],
    selected_hashes: List[Optional[int]],
) -> bool:
    if difference_hash is None:
        return False
    for existing, other_hash in zip(selected_frames, selected_hashes):
        if other_hash is None:
            continue
        if (difference_hash ^ other_hash).bit_count() > 5:
            continue
        current_ocr = _normalized_text(frame.get("ocr_text"))
        existing_ocr = _normalized_text(existing.get("ocr_text"))
        if current_ocr and existing_ocr:
            if SequenceMatcher(None, current_ocr, existing_ocr).ratio() >= 0.82:
                return True
            continue
        current_description = _normalized_text(frame.get("visual_description"))
        existing_description = _normalized_text(existing.get("visual_description"))
        if (
            current_description
            and existing_description
            and SequenceMatcher(None, current_description, existing_description).ratio() >= 0.9
        ):
            return True
    return False


def select_educational_frames(
    frames: List[Dict[str, Any]],
    max_frames: int = 8,
) -> List[Dict[str, Any]]:
    """Keep useful lecture visuals and avoid repeating the same slide evidence."""
    selected: List[Dict[str, Any]] = []
    selected_hashes: List[Optional[int]] = []
    ordered_frames = sorted(
        frames,
        key=lambda frame: (
            float(frame.get("timestamp") or 0),
            int(frame.get("id") or 0),
        ),
    )
    for frame in ordered_frames:
        if frame.get("id") is None or not _is_educational_frame(frame):
            continue
        is_blurry, difference_hash = _image_quality_signals(frame)
        if is_blurry and not _has_substantive_ocr(frame.get("ocr_text") or ""):
            continue
        if (
            _is_near_duplicate(frame, selected)
            or _hash_is_duplicate(frame, difference_hash, selected, selected_hashes)
        ):
            continue
        selected.append(frame)
        selected_hashes.append(difference_hash)
        if len(selected) >= max(1, max_frames):
            break
    return selected
