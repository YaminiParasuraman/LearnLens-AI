from app.api.v1.endpoints.health import system_router
from app.main import app


EXPECTED_ROUTE_OPERATIONS = {
    ("GET", "/"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("GET", "/api/auth/me"),
    ("PUT", "/api/auth/profile"),
    ("PUT", "/api/auth/password"),
    ("GET", "/api/auth/preferences"),
    ("PUT", "/api/auth/preferences"),
    ("POST", "/api/auth/clear-history"),
    ("GET", "/api/auth/storage"),
    ("GET", "/api/auth/export"),
    ("DELETE", "/api/auth/account"),
    ("GET", "/api/videos/{video_id}/frames/{frame_id}/image"),
    ("GET", "/api/health"),
    ("GET", "/api/search"),
    ("GET", "/api/videos"),
    ("GET", "/api/videos/{video_id}"),
    ("POST", "/api/videos/upload"),
    ("POST", "/api/videos/youtube"),
    ("DELETE", "/api/videos/{video_id}"),
    ("POST", "/api/videos/{video_id}/retry"),
    ("GET", "/api/videos/{video_id}/frames"),
    ("POST", "/api/videos/{video_id}/frames/ocr"),
    ("POST", "/api/videos/{video_id}/media-token"),
    ("GET", "/api/videos/{video_id}/stream"),
    ("GET", "/api/videos/{video_id}/status"),
    ("GET", "/api/conversations"),
    ("GET", "/api/quizzes"),
    ("GET", "/api/notes"),
    ("GET", "/api/videos/{video_id}/notes"),
    ("GET", "/api/videos/{video_id}/notes/export/pdf"),
    ("GET", "/api/videos/{video_id}/notes/export/docx"),
    ("POST", "/api/videos/{video_id}/notes/generate"),
    ("GET", "/api/videos/{video_id}/quizzes"),
    ("POST", "/api/videos/{video_id}/quizzes/generate"),
    ("POST", "/api/videos/{video_id}/quizzes/submit"),
    ("GET", "/api/conversations/{conversation_id}"),
    ("DELETE", "/api/conversations/{conversation_id}"),
    ("POST", "/api/chat"),
    ("GET", "/api/videos/{video_id}/chunks"),
}


def test_existing_route_operations_remain_registered():
    actual_operations = {
        (method.upper(), path)
        for path, path_operations in app.openapi()["paths"].items()
        for method in path_operations
        if method in {"get", "post", "put", "patch", "delete"}
    }

    assert actual_operations == EXPECTED_ROUTE_OPERATIONS


def test_application_routes_keep_non_api_endpoints():
    assert {route.path for route in system_router.routes} >= {
        "/",
        "/favicon.ico",
        "/health",
    }
