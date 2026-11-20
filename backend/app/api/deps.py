from typing import Generator, Optional
from fastapi import Depends, HTTPException, Query, status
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
    auth_token: Optional[str] = Query(None, alias="token"),
    db: Session = Depends(get_db)
):
    """
    FastAPI dependency that extracts and validates the JWT Bearer token (from Header or Query param),
    then returns the authenticated User object.
    Supports ?token=... for HTML5 video and image tags where custom headers cannot be set.
    Raises 401 if token is missing, invalid, or user not found.
    """
    actual_token = token or auth_token
    if not actual_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"}
        )

    from app.core.security import decode_access_token
    payload = decode_access_token(actual_token)
    if not payload:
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


def get_current_user_optional(
    token: Optional[str] = Depends(oauth2_scheme),
    auth_token: Optional[str] = Query(None, alias="token"),
    db: Session = Depends(get_db)
):
    """
    Optional auth dependency: returns User if token is valid, None otherwise.
    Use for endpoints that work with or without authentication.
    """
    actual_token = token or auth_token
    if not actual_token:
        return None
    try:
        from app.core.security import decode_access_token
        payload = decode_access_token(actual_token)
        if not payload:
            return None
        user_id = payload.get("sub")
        if not user_id:
            return None
        from app.models.models import User
        return db.query(User).filter(User.id == int(user_id)).first()
    except Exception:
        return None
