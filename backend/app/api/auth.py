"""
Authentication API endpoints: Register, Login, and Get Current User.
"""
import re
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models.models import User
from app.schemas.schemas import (
    UserCreate, 
    UserLogin, 
    UserResponse, 
    TokenResponse,
    UserProfileUpdate,
    UserPasswordUpdate,
    UserPreferencesUpdate
)
from app.core.security import hash_password, verify_password, create_access_token

router = APIRouter(prefix="/auth", tags=["Authentication"])


def validate_password_strength(password: str) -> None:
    """
    Validate that password meets security requirements:
    - Minimum 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one number
    """
    if len(password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters long."
        )
    if not re.search(r"[A-Z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one uppercase letter."
        )
    if not re.search(r"[a-z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one lowercase letter."
        )
    if not re.search(r"\d", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one number."
        )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(user_data: UserCreate, db: Session = Depends(get_db)):
    """
    Register a new user account:
    - Validates email uniqueness
    - Enforces password strength
    - Hashes password securely via PBKDF2-HMAC-SHA256 (never stores plain text)
    - Saves user record in SQLite database
    - Establishes authenticated JWT session immediately
    """
    clean_email = user_data.email.lower().strip()
    clean_name = user_data.full_name.strip()

    if not clean_name or len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Full name must be at least 2 characters long."
        )

    # 1. Email format check
    email_regex = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
    if not re.match(email_regex, clean_email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid email address."
        )

    # 2. Check for duplicate account
    existing = db.query(User).filter(User.email == clean_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists. Please sign in instead."
        )

    # 3. Validate password strength
    validate_password_strength(user_data.password)

    # 4. Securely hash password and store
    user = User(
        full_name=clean_name,
        email=clean_email,
        hashed_password=hash_password(user_data.password),
        is_active=1
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # 5. Return JWT token and user profile to establish authenticated session
    token = create_access_token(data={"sub": str(user.id), "email": user.email})
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(credentials: UserLogin, db: Session = Depends(get_db)):
    """Authenticate user credentials and return a JWT token."""
    clean_email = credentials.email.lower().strip()
    user = db.query(User).filter(User.email == clean_email).first()
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated."
        )

    token = create_access_token(data={"sub": str(user.id), "email": user.email})
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user's profile and preferences."""
    return current_user


@router.put("/profile", response_model=UserResponse)
def update_profile(
    profile_data: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Allow user to update their full name or email address."""
    if profile_data.full_name is not None:
        name = profile_data.full_name.strip()
        if len(name) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Full name must be at least 2 characters long."
            )
        current_user.full_name = name

    if profile_data.email is not None:
        email = profile_data.email.lower().strip()
        email_regex = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
        if not re.match(email_regex, email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please provide a valid email address."
            )
        # Check if email is already taken by another user
        existing = db.query(User).filter(User.email == email, User.id != current_user.id).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email address is already in use by another account."
            )
        current_user.email = email

    db.commit()
    db.refresh(current_user)
    return current_user


@router.put("/password")
def change_password(
    pwd_data: UserPasswordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Securely change user password after verifying current password."""
    if not verify_password(pwd_data.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The current password you entered is incorrect."
        )

    validate_password_strength(pwd_data.new_password)
    current_user.hashed_password = hash_password(pwd_data.new_password)
    db.commit()
    return {"message": "Password updated successfully."}


@router.get("/preferences")
def get_user_preferences(current_user: User = Depends(get_current_user)):
    """Retrieve settings preferences for the authenticated user."""
    import json
    if not current_user.preferences:
        return {}
    try:
        return json.loads(current_user.preferences)
    except Exception:
        return {}


@router.put("/preferences")
def update_user_preferences(
    pref_data: UserPreferencesUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Save all user platform settings associated strictly with their account."""
    import json
    current_user.preferences = json.dumps(pref_data.preferences)
    db.commit()
    return {"message": "Preferences saved successfully.", "preferences": pref_data.preferences}


@router.post("/clear-history")
def clear_user_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Clear conversation history messages strictly for the authenticated user."""
    from app.models.models import Conversation, Message, Video
    try:
        # Find all conversations belonging to the current user
        user_convs = db.query(Conversation).join(Video, Conversation.video_id == Video.id).filter(
            (Conversation.user_id == current_user.id) |
            (Conversation.user_id.is_(None) & (Video.owner_user_id == current_user.id))
        ).all()
        conv_ids = [c.id for c in user_convs]
        if conv_ids:
            db.query(Message).filter(Message.conversation_id.in_(conv_ids)).delete(synchronize_session=False)
            db.query(Conversation).filter(Conversation.id.in_(conv_ids)).delete(synchronize_session=False)
            db.commit()
        return {"message": "Conversation history cleared successfully."}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to clear history: {str(e)}")
