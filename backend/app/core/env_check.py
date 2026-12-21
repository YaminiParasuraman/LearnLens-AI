"""Production environment validation command.

Run with:
    python -m app.core.env_check
"""

import importlib
import os
import shutil
import sys
from pathlib import Path

from app.core.config import settings


def check_env() -> int:
    errors = []
    warnings = []

    # 1. Required Python packages
    for pkg in ("fastapi", "sqlalchemy", "uvicorn", "faster_whisper", "sentence_transformers", "groq"):
        try:
            importlib.import_module(pkg)
        except Exception as exc:
            errors.append(f"Required Python package missing ({pkg}): {exc}")

    # 2. External binaries
    if not shutil.which("ffmpeg"):
        errors.append("Required binary missing from PATH: ffmpeg")
    if not shutil.which("tesseract"):
        warnings.append("Optional/OCR binary missing from PATH: tesseract (OCR will be skipped or fail)")

    # 3. Storage & SQLite permissions
    for label, path_str in (("UPLOAD_DIR", settings.UPLOAD_DIR), ("FRAMES_DIR", settings.FRAMES_DIR)):
        p = Path(path_str)
        try:
            p.mkdir(parents=True, exist_ok=True)
            if not os.access(p, os.W_OK):
                errors.append(f"Directory not writable ({label}): {p}")
        except Exception as exc:
            errors.append(f"Cannot access {label} ({p}): {exc}")

    # 4. Disk space
    try:
        free_gb = shutil.disk_usage(settings.UPLOAD_DIR).free / (1024 ** 3)
        if free_gb < 1.0:
            warnings.append(f"Low disk space: {free_gb:.2f} GB free")
    except Exception as exc:
        warnings.append(f"Disk space check failed: {exc}")

    # 5. Credentials & Production config (never print secret values)
    if not settings.GROQ_API_KEY:
        warnings.append("External API credential missing: GROQ_API_KEY")
    if settings.ENVIRONMENT == "production":
        if not settings.SECRET_KEY or len(settings.SECRET_KEY) < 32:
            errors.append("Configuration error: SECRET_KEY must be >= 32 chars in production")
        if settings.DEBUG:
            errors.append("Configuration error: DEBUG must be False in production")

    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}")

    if not errors and not warnings:
        print("[OK] Environment validation passed.")
    elif not errors:
        print("[OK] Environment validation passed with warnings.")
    else:
        print("[FAIL] Environment validation failed.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(check_env())
