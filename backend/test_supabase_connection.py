"""
Safe read-only Supabase PostgreSQL connection test for LearnLens AI.
Executes only `SELECT 1` without modifying tables or records.
"""
import re
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

# Ensure backend/ is on sys.path and load existing project settings (.env)
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings


def mask_url_credentials(msg: str) -> str:
    """Redact any password or connection string credentials from error output."""
    return re.sub(r"://([^:]+):([^@]+)@", r"://\1:***@", str(msg))


def main() -> int:
    db_url = settings.sqlalchemy_database_url
    if not db_url.startswith("postgresql"):
        print(
            f"[ERROR] DATABASE_URL is not configured for PostgreSQL (detected scheme: '{db_url.split('://')[0]}')."
        )
        print("Update DATABASE_URL in backend/.env to your Supabase PostgreSQL URI and try again.")
        return 1

    engine = None
    try:
        engine = create_engine(db_url, pool_pre_ping=True)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1")).scalar()
            if result == 1:
                print("PostgreSQL connection successful")
                print("SELECT 1 executed successfully")
                return 0
            print(f"[ERROR] Unexpected SELECT 1 result: {result}")
            return 1
    except Exception as exc:
        print(f"[ERROR] PostgreSQL connection failed: {mask_url_credentials(exc)}")
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
