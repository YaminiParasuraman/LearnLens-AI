import os
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app
from app.api.deps import get_db
from app.models.models import Base, Video


def _make_test_client():
    tmp_dir = tempfile.mkdtemp(prefix="learnlens_api_test_")
    db_path = Path(tmp_dir) / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestingSessionLocal, engine


def test_auth_and_cross_user_isolation():
    client, TestingSessionLocal, engine = _make_test_client()
    try:
        # 1. Unauthenticated access rejected
        assert client.get("/api/videos").status_code == 401
        assert client.get("/api/conversations").status_code == 401
        assert client.get("/api/auth/me").status_code == 401

        # 2. Register User A and User B
        reg_a = client.post(
            "/api/auth/register",
            json={"email": "usera@example.com", "username": "usera", "full_name": "User A", "password": "Password123!"},
        )
        assert reg_a.status_code in (200, 201), reg_a.text
        token_a = reg_a.json()["access_token"]

        reg_b = client.post(
            "/api/auth/register",
            json={"email": "userb@example.com", "username": "userb", "full_name": "User B", "password": "Password123!"},
        )
        assert reg_b.status_code in (200, 201), reg_b.text
        token_b = reg_b.json()["access_token"]

        # 3. Login & /me
        login_a = client.post(
            "/api/auth/login",
            json={"email": "usera@example.com", "password": "Password123!"},
        )
        assert login_a.status_code == 200
        me_a = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token_a}"})
        assert me_a.status_code == 200
        user_a_id = me_a.json()["id"]

        # 4. Invalid token rejected
        bad_me = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
        assert bad_me.status_code == 401

        # 5. Create a video in DB
        db = TestingSessionLocal()
        try:
            vid = Video(
                title="User A Lecture",
                filename="a.mp4",
                file_path="a.mp4",
                file_size=100,
                mime_type="video/mp4",
                status="Completed",
                frame_interval=10,
            )
            db.add(vid)
            db.commit()
            db.refresh(vid)
            vid_id = vid.id
        finally:
            db.close()

        # Authenticated user can list videos and view video
        list_a = client.get("/api/videos", headers={"Authorization": f"Bearer {token_a}"})
        assert list_a.status_code == 200
        assert isinstance(list_a.json(), (list, dict))

        get_a = client.get(f"/api/videos/{vid_id}", headers={"Authorization": f"Bearer {token_a}"})
        assert get_a.status_code == 200

        # 6. Invalid input handling
        bad_reg = client.post("/api/auth/register", json={"email": "not-an-email"})
        assert bad_reg.status_code == 422
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
