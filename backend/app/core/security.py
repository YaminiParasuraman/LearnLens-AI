"""
Lightweight JWT creation/verification and secure password hashing utilities.
Uses standard library (hashlib, hmac, base64, json, secrets) and cryptography
already available in the environment, with zero extra external dependencies.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Optional

from app.core.config import settings


# ─── Password Hashing (PBKDF2-HMAC-SHA256) ────────────────

def hash_password(password: str) -> str:
    """
    Hash a password securely using PBKDF2 with SHA-256 and a random salt.
    Format: pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>
    """
    salt = secrets.token_hex(16)
    iterations = 260_000
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations
    )
    return f"pbkdf2_sha256${iterations}${salt}${derived.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a stored PBKDF2 hash."""
    try:
        parts = hashed_password.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        iterations = int(parts[1])
        salt = parts[2]
        expected_hash = parts[3]
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations
        )
        return hmac.compare_digest(derived.hex(), expected_hash)
    except Exception:
        return False


# ─── JWT (HS256) Token Creation & Verification ───────────

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")


def _b64url_decode(s: str) -> bytes:
    padding = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + padding)


def create_access_token(data: dict, expires_delta_seconds: Optional[int] = None) -> str:
    """Create a signed JWT HS256 access token."""
    header = {"alg": "HS256", "typ": "JWT"}
    to_encode = data.copy()

    exp_duration = expires_delta_seconds or (settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    to_encode["exp"] = int(time.time()) + exp_duration

    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(to_encode, separators=(",", ":")).encode("utf-8"))

    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
    signature = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        signing_input,
        hashlib.sha256
    ).digest()
    sig_b64 = _b64url_encode(signature)

    return f"{header_b64}.{payload_b64}.{sig_b64}"


def decode_access_token(token: str) -> Optional[dict]:
    """Decode and validate a JWT HS256 token. Returns payload dict or None."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None

        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
        expected_sig = hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            signing_input,
            hashlib.sha256
        ).digest()

        if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
            return None

        payload_bytes = _b64url_decode(payload_b64)
        payload = json.loads(payload_bytes.decode("utf-8"))

        # Verify expiration
        exp = payload.get("exp")
        if exp is not None and time.time() > exp:
            return None

        return payload
    except Exception:
        return None


def create_media_token(user_id: int, video_id: int, expires_delta_seconds: int = 300) -> str:
    """Create a short-lived, resource-scoped JWT for media streaming/frame image access."""
    return create_access_token(
        {"sub": str(user_id), "vid": int(video_id), "scope": "media"},
        expires_delta_seconds=expires_delta_seconds,
    )


def decode_media_token(token: str, expected_video_id: Optional[int] = None) -> Optional[dict]:
    """Validate a short-lived media token and verify its scope and video_id."""
    payload = decode_access_token(token)
    if not payload or payload.get("scope") != "media":
        return None
    if expected_video_id is not None and payload.get("vid") != int(expected_video_id):
        return None
    return payload
