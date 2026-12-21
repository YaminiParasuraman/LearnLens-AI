from typing import NoReturn

from fastapi import HTTPException

from app.services.ai_service import GroqAPIError


def _raise_groq_http_error(error: GroqAPIError) -> NoReturn:
    http_status = error.status_code if error.status_code in (429, 503) else 502
    raise HTTPException(status_code=http_status, detail=str(error)) from error
