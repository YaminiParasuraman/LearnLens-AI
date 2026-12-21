"""Compatibility exports for the former authentication module."""
from app.api.routers.auth import (
    change_password,
    clear_user_history,
    delete_account,
    export_personal_data,
    get_me,
    get_storage_summary,
    get_user_preferences,
    login,
    register,
    router,
    update_profile,
    update_user_preferences,
    validate_password_strength,
)
