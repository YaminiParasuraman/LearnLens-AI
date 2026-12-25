"""
Authentication API endpoints: Register, Login, and Get Current User.
"""
import re
import json
import os
import shutil
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models.models import (
    User,
    Video,
    Conversation,
    Message,
    Transcript,
    TranscriptChunk,
    VideoFrame,
    StudyNote,
    Quiz,
    ProcessingJob,
)
from app.schemas.schemas import (
    UserCreate, 
    UserLogin, 
    UserResponse, 
    TokenResponse,
    UserProfileUpdate,
    UserPasswordUpdate,
    UserPreferencesUpdate,
    UserDeleteRequest,
)
from app.core.security import hash_password, verify_password, create_access_token
from app.core.config import settings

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

    if profile_data.display_name is not None:
        display_name = profile_data.display_name.strip()
        if len(display_name) > 255:
            raise HTTPException(status_code=400, detail="Display name must be 255 characters or fewer.")
        current_user.display_name = display_name or None

    if profile_data.avatar_data is not None:
        avatar = profile_data.avatar_data
        if avatar and not (
            avatar.startswith("data:image/jpeg;base64,")
            or avatar.startswith("data:image/png;base64,")
            or avatar.startswith("data:image/webp;base64,")
        ):
            raise HTTPException(status_code=400, detail="Profile picture must be a JPG, PNG or WebP image.")
        if len(avatar) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Profile picture is too large.")
        current_user.avatar_data = avatar or None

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
    allowed_themes = {"light", "dark", "system"}
    allowed_accents = {"indigo", "purple", "blue", "emerald"}
    allowed_answer_styles = {
        "simple", "academic", "beginner", "technical", "exam",
        "conversational", "exam_focused",
    }
    allowed_answer_lengths = {"short", "medium", "detailed"}
    allowed_languages = {"automatic", "english", "tamil", "auto", "en"}
    allowed_response_formats = {"paragraphs", "bullets", "structured"}
    allowed_learning_modes = {"study", "quick", "deep", "coding"}
    allowed_transcript_sources = {
        "captions", "whisper", "hybrid",
        "youtube_captions", "whisper_cloud", "youtube", "cloud",
    }
    allowed_intervals = {5, 10, 15, 30, 60}

    preferences = pref_data.preferences
    if "theme" in preferences and preferences["theme"] not in allowed_themes:
        raise HTTPException(status_code=400, detail="Invalid theme preference.")
    if "accentColor" in preferences and preferences["accentColor"] not in allowed_accents:
        raise HTTPException(status_code=400, detail="Invalid accent preference.")
    if "answerStyle" in preferences and preferences["answerStyle"] not in allowed_answer_styles:
        raise HTTPException(status_code=400, detail="Invalid AI answer style.")
    if "answerLength" in preferences and preferences["answerLength"] not in allowed_answer_lengths:
        raise HTTPException(status_code=400, detail="Invalid AI answer length.")
    if "language" in preferences and preferences["language"] not in allowed_languages:
        raise HTTPException(status_code=400, detail="Invalid response language.")
    if "responseFormat" in preferences and preferences["responseFormat"] not in allowed_response_formats:
        raise HTTPException(status_code=400, detail="Invalid response format.")
    if "learningMode" in preferences and preferences["learningMode"] not in allowed_learning_modes:
        raise HTTPException(status_code=400, detail="Invalid learning mode.")
    if "transcriptPreference" in preferences and preferences["transcriptPreference"] not in allowed_transcript_sources:
        raise HTTPException(status_code=400, detail="Invalid transcript source.")
    if "frameInterval" in preferences:
        try:
            interval = int(preferences["frameInterval"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid frame interval.")
        if interval not in allowed_intervals:
            raise HTTPException(status_code=400, detail="Frame interval must be 5, 10, 15, 30 or 60 seconds.")
        preferences["frameInterval"] = str(interval)

    boolean_keys = (
        "showTimestamps", "showTranscriptEvidence", "showVisualEvidence",
        "ocrPreference", "slideTextExtraction", "diagramDetection", "codeDetection",
        "audioTranscription", "autoLanguageDetection", "enableNotifications",
        "processingCompleted", "processingFailed", "notesGenerated",
        "quizCompleted", "aiTaskCompleted", "aiTaskFailed", "securityAlerts",
        "inAppNotifications", "emailNotifications", "browserNotifications",
        "includeExamples", "includeCodeExamples", "explainTechnicalTerms",
        "reduceAnimations", "shareAnonymousAnalytics",
    )
    for key in boolean_keys:
        if key in preferences and not isinstance(preferences[key], bool):
            raise HTTPException(status_code=400, detail=f"{key} must be true or false.")

    existing = {}
    if current_user.preferences:
        try:
            existing = json.loads(current_user.preferences)
        except Exception:
            existing = {}
    merged = {**existing, **preferences}
    current_user.preferences = json.dumps(merged)
    db.commit()
    return {"message": "Preferences saved successfully.", "preferences": merged}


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


@router.get("/storage")
def get_storage_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return measurable storage statistics for the authenticated user's data."""
    videos = db.query(Video).filter(Video.owner_user_id == current_user.id).all()
    video_ids = [video.id for video in videos]
    frame_count = (
        db.query(VideoFrame).filter(VideoFrame.video_id.in_(video_ids)).count()
        if video_ids else 0
    )
    chunk_count = (
        db.query(TranscriptChunk).filter(TranscriptChunk.video_id.in_(video_ids)).count()
        if video_ids else 0
    )
    recorded_video_bytes = sum(int(video.file_size or 0) for video in videos)
    frame_bytes = 0
    frames_root = settings.frames_path / str(current_user.id)
    if frames_root.exists():
        for root, _, filenames in os.walk(frames_root):
            frame_bytes += sum(
                os.path.getsize(os.path.join(root, name))
                for name in filenames
                if os.path.isfile(os.path.join(root, name))
            )
    uploaded_file_bytes = 0
    for video in videos:
        if video.file_path and os.path.isfile(video.file_path):
            try:
                uploaded_file_bytes += os.path.getsize(video.file_path)
            except OSError:
                pass
    duration_seconds = sum(float(video.duration or 0) for video in videos)
    return {
        "uploadedVideos": len(videos),
        "totalDurationSeconds": duration_seconds,
        "extractedFrames": frame_count,
        "transcriptChunks": chunk_count,
        "databaseStorageAvailable": False,
        "videoFileBytes": max(recorded_video_bytes, uploaded_file_bytes),
        "frameFileBytes": frame_bytes,
        "measuredFileBytes": max(recorded_video_bytes, uploaded_file_bytes) + frame_bytes,
    }


@router.get("/export")
def export_personal_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export the authenticated user's profile and associated application data as JSON."""
    videos = db.query(Video).filter(Video.owner_user_id == current_user.id).all()
    video_ids = [video.id for video in videos]
    conversations = (
        db.query(Conversation).filter(Conversation.user_id == current_user.id).all()
    )
    messages = []
    for conversation in conversations:
        for message in db.query(Message).filter(Message.conversation_id == conversation.id).all():
            messages.append({
                "conversationId": conversation.id,
                "sender": message.sender,
                "text": message.text,
                "evidenceTimestamp": message.evidence_timestamp,
                "evidenceText": message.evidence_text,
                "createdAt": message.created_at.isoformat() if message.created_at else None,
            })

    try:
        preferences = json.loads(current_user.preferences) if current_user.preferences else {}
    except Exception:
        preferences = {}

    return {
        "profile": {
            "fullName": current_user.full_name,
            "displayName": current_user.display_name,
            "email": current_user.email,
            "createdAt": current_user.created_at.isoformat() if current_user.created_at else None,
        },
        "preferences": preferences,
        "videos": [
            {
                "id": video.id,
                "title": video.title,
                "durationSeconds": video.duration,
                "createdAt": video.created_at.isoformat() if video.created_at else None,
            }
            for video in videos
        ],
        "conversations": [
            {
                "id": conversation.id,
                "videoId": conversation.video_id,
                "title": conversation.title,
                "createdAt": conversation.created_at.isoformat() if conversation.created_at else None,
            }
            for conversation in conversations
        ],
        "messages": messages,
    }


@router.delete("/account")
def delete_account(
    request: UserDeleteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Permanently delete the authenticated user's account and associated data."""
    if request.confirmation.strip().upper() != "DELETE":
        raise HTTPException(status_code=400, detail='Type DELETE to confirm account deletion.')
    if not verify_password(request.password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="The password you entered is incorrect.")

    try:
        videos = db.query(Video).filter(Video.owner_user_id == current_user.id).all()
        for video in videos:
            video_folder = settings.frames_path / str(current_user.id) / str(video.id)
            if video_folder.exists():
                shutil.rmtree(video_folder, ignore_errors=True)
            if video.file_path and os.path.isfile(video.file_path):
                os.remove(video.file_path)

        db.delete(current_user)
        db.commit()
        return {"message": "Account and associated data deleted successfully."}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to delete the account.")
