import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings


DEVELOPMENT_SECRET = "learnlens-development-only-secret-key-not-for-production"


def test_development_signing_key_is_stable_without_environment_configuration(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)

    first = Settings(_env_file=None)
    second = Settings(_env_file=None)

    assert first.SECRET_KEY == DEVELOPMENT_SECRET
    assert second.SECRET_KEY == first.SECRET_KEY


def test_production_rejects_the_development_signing_key():
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        SECRET_KEY=DEVELOPMENT_SECRET,
    )

    with pytest.raises(RuntimeError, match="Invalid SECRET_KEY for production"):
        settings.validate_security()
