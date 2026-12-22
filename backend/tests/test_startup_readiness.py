import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app


def test_startup_readiness_middleware():
    client = TestClient(app)

    app.state.startup_ready = False
    app.state.startup_error = None
    r_pending = client.get("/api/videos")
    assert r_pending.status_code == 503
    assert "initializing" in r_pending.json()["detail"].lower()

    # /api/health is excluded
    r_health = client.get("/api/health")
    assert r_health.status_code == 200

    # startup_error returns 503
    app.state.startup_error = "db error"
    r_err = client.get("/api/videos")
    assert r_err.status_code == 503
    assert "startup initialization failure" in r_err.json()["detail"].lower()

    # Once ready, /api/videos proceeds normally (401 unauthenticated, not 503)
    app.state.startup_ready = True
    app.state.startup_error = None
    r_ready = client.get("/api/videos")
    assert r_ready.status_code == 401
