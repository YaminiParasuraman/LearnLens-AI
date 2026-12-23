import hmac
from typing import Generator, Optional
from fastapi import Depends, Header, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.db.session import SessionLocal

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def get_db() -> Generator:
    """
    FastAPI dependency yielding an independent database session per request.
    Closes automatically when request finishes to prevent memory/connection leaks.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    """
    FastAPI dependency that extracts and validates the JWT Bearer token from the Authorization header,
    then returns the authenticated User object.
    Raises 401 if token is missing, invalid, or user not found.
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"}
        )

    from app.core.security import decode_access_token
    payload = decode_access_token(token)
    if not payload or payload.get("scope") == "media":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )

    from app.models.models import User
    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    return user


def get_media_user(
    video_id: int,
    token: Optional[str] = Depends(oauth2_scheme),
    media_token: Optional[str] = Query(None, alias="media_token"),
    db: Session = Depends(get_db),
):
    """
    Authenticate media requests (video stream / frame images) via Bearer header
    or a short-lived, video-scoped ?media_token=... query parameter.
    """
    from app.core.security import decode_access_token, decode_media_token
    from app.models.models import User

    payload = None
    if token:
        payload = decode_access_token(token)
        if payload and payload.get("scope") == "media":
            payload = None
    elif media_token:
        payload = decode_media_token(media_token, expected_video_id=video_id)

    if not payload or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired media token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


def get_current_user_optional(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    """
    Optional auth dependency: returns User if token is valid, None otherwise.
    Use for endpoints that work with or without authentication.
    """
    if not token:
        return None
    try:
        from app.core.security import decode_access_token
        payload = decode_access_token(token)
        if not payload or payload.get("scope") == "media":
            return None
        user_id = payload.get("sub")
        if not user_id:
            return None
        from app.models.models import User
        return db.query(User).filter(User.id == int(user_id)).first()
    except Exception:
        return None


def verify_worker_token(
    authorization: Optional[str] = Header(None),
    x_worker_token: Optional[str] = Header(None),
) -> str:
    """Authenticate local worker requests using constant-time token comparison."""
    from app.core.config import settings

    expected = (settings.WORKER_API_TOKEN or "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Worker authentication is not configured.",
        )

    provided = ""
    if x_worker_token:
        provided = x_worker_token.strip()
    elif authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid worker token.",
        )
    return provided
