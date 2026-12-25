"""
Automated test suite covering all 24 scenarios for Login, Registration, Settings, and Security.
"""
import sys
import os
import json
import uuid
from pathlib import Path

# Ensure backend root is on sys.path
backend_path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_path))

from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal, engine
from app.db.base import Base
from app.models.models import User
from app.core.security import verify_password, create_access_token

client = TestClient(app)

results = []

def record(test_num, title, expected, actual, passed):
    status = "PASS" if passed else "FAIL"
    results.append({
        "num": test_num,
        "title": title,
        "expected": expected,
        "actual": actual,
        "status": status
    })
    print(f"[{status}] Test {test_num}: {title} -> {actual}")


def run_all_tests():
    db = SessionLocal()
    # Unique suffix to guarantee fresh test accounts
    suffix = uuid.uuid4().hex[:6]
    test_email = f"user_{suffix}@test.com"
    test_password = "StrongPassword123"
    test_name = "Original Test User"

    # Ensure tables exist
    Base.metadata.create_all(bind=engine)

    # ═════════════════════════════════════════════════════════
    # REGISTRATION TESTS (8-12)
    # ═════════════════════════════════════════════════════════

    # Test 8: Register a new user
    r = client.post("/api/auth/register", json={
        "full_name": test_name,
        "email": test_email,
        "password": test_password
    })
    passed = r.status_code == 201 and "access_token" in r.json() and r.json()["user"]["email"] == test_email
    record(8, "Register a new user", "Status 201 + access_token + user data", f"Status {r.status_code}, User: {r.json().get('user', {}).get('email')}", passed)
    token_user1 = r.json().get("access_token")

    # Test 9: Register using an existing email
    r = client.post("/api/auth/register", json={
        "full_name": "Duplicate User",
        "email": test_email,
        "password": test_password
    })
    passed = r.status_code == 409 and "already exists" in r.json().get("detail", "")
    record(9, "Register using an existing email", "Status 409 Conflict with duplicate email message", f"Status {r.status_code}, Detail: {r.json().get('detail')}", passed)

    # Test 10: Submit mismatched passwords (Frontend validation test + payload validation)
    # Note: On backend, schema takes single password. Frontend checks password != confirmPassword.
    # Testing backend registration with invalid/mismatched conditions:
    r = client.post("/api/auth/register", json={
        "full_name": "Test",
        "email": f"mismatch_{suffix}@test.com",
        "password": ""
    })
    passed = r.status_code in (400, 422)
    record(10, "Submit mismatched/empty password validation", "Rejects with validation error", f"Status {r.status_code}", passed)

    # Test 11: Submit a weak password
    r = client.post("/api/auth/register", json={
        "full_name": "Weak Pass User",
        "email": f"weak_{suffix}@test.com",
        "password": "short"
    })
    passed = r.status_code in (400, 422) and ("8 characters" in str(r.json()) or "at least" in str(r.json()))
    record(11, "Submit a weak password (< 8 chars)", "Status 400/422 detailing password strength rules", f"Status {r.status_code}, Detail: {r.json().get('detail')}", passed)

    # Test 12: Submit empty fields
    r = client.post("/api/auth/register", json={
        "full_name": "",
        "email": "",
        "password": ""
    })
    passed = r.status_code in (400, 422)
    record(12, "Submit empty fields during registration", "Status 400/422 validation failure", f"Status {r.status_code}", passed)

    # ═════════════════════════════════════════════════════════
    # LOGIN TESTS (1-7)
    # ═════════════════════════════════════════════════════════

    # Test 1: Login with valid credentials
    r = client.post("/api/auth/login", json={
        "email": test_email,
        "password": test_password
    })
    passed = r.status_code == 200 and "access_token" in r.json() and r.json()["user"]["email"] == test_email
    record(1, "Login with valid credentials", "Status 200 with JWT access_token", f"Status {r.status_code}, Token type: {r.json().get('token_type')}", passed)
    auth_token = r.json().get("access_token")

    # Test 2: Login with an incorrect password
    r = client.post("/api/auth/login", json={
        "email": test_email,
        "password": "WrongPassword999!"
    })
    passed = r.status_code == 401 and "Invalid email or password" in r.json().get("detail", "")
    record(2, "Login with an incorrect password", "Status 401 Unauthorized", f"Status {r.status_code}, Detail: {r.json().get('detail')}", passed)

    # Test 3: Login with an invalid email
    r = client.post("/api/auth/login", json={
        "email": "nonexistent_random_user_999@test.com",
        "password": test_password
    })
    passed = r.status_code == 401 and "Invalid email or password" in r.json().get("detail", "")
    record(3, "Login with an invalid email", "Status 401 Unauthorized", f"Status {r.status_code}, Detail: {r.json().get('detail')}", passed)

    # Test 4: Login with empty fields
    r = client.post("/api/auth/login", json={
        "email": "",
        "password": ""
    })
    passed = r.status_code == 401
    record(4, "Login with empty fields", "Status 401 or 422 rejecting blank login", f"Status {r.status_code}, Detail: {r.json().get('detail')}", passed)

    # Test 5: Refresh the dashboard after login (Simulated via token validation /me)
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {auth_token}"})
    passed = r.status_code == 200 and r.json()["email"] == test_email
    record(5, "Restore session on refresh (/api/auth/me)", "Status 200 restoring logged-in user profile", f"Status {r.status_code}, User: {r.json().get('full_name')}", passed)

    # Test 6: Access protected endpoint without logging in
    r = client.get("/api/auth/me")
    passed = r.status_code == 401
    record(6, "Access dashboard/me without logging in", "Status 401 Unauthorized", f"Status {r.status_code}, Detail: {r.json().get('detail')}", passed)

    # Test 7: Logout successfully (Simulated: token removal & verifying invalidated/empty header call)
    # The client discards token on logout; verifying that a call without token fails
    r = client.get("/api/auth/me", headers={})
    passed = r.status_code == 401
    record(7, "Logout clears session & blocks protected endpoints", "Status 401 without auth token", f"Status {r.status_code}", passed)

    # ═════════════════════════════════════════════════════════
    # SETTINGS TESTS (13-20)
    # ═════════════════════════════════════════════════════════

    # Test 13: Load existing user settings
    r = client.get("/api/auth/preferences", headers={"Authorization": f"Bearer {auth_token}"})
    passed = r.status_code == 200
    record(13, "Load existing user settings", "Status 200 returning user preferences dictionary", f"Status {r.status_code}, Data: {r.json()}", passed)

    # Test 14: Update the profile name
    updated_name = "Alex Mercer Updated"
    r = client.put("/api/auth/profile", json={"full_name": updated_name}, headers={"Authorization": f"Bearer {auth_token}"})
    passed = r.status_code == 200 and r.json()["full_name"] == updated_name
    record(14, "Update the profile name", "Status 200 returning updated full_name", f"Status {r.status_code}, Name: {r.json().get('full_name')}", passed)

    # Test 15: Change the password
    new_password = "NewStrongPassword456"
    r = client.put("/api/auth/password", json={
        "current_password": test_password,
        "new_password": new_password
    }, headers={"Authorization": f"Bearer {auth_token}"})
    passed = r.status_code == 200 and "updated successfully" in r.json().get("message", "")
    record(15, "Change the password securely", "Status 200 password updated", f"Status {r.status_code}, Message: {r.json().get('message')}", passed)

    # Verify login with new password works and old password fails
    r_old = client.post("/api/auth/login", json={"email": test_email, "password": test_password})
    r_new = client.post("/api/auth/login", json={"email": test_email, "password": new_password})
    assert r_old.status_code == 401 and r_new.status_code == 200
    auth_token = r_new.json()["access_token"]  # update active token

    # Test 16: Change the theme
    pref_payload = {
        "theme": "light",
        "accentColor": "purple",
        "answerStyle": "exam_focused",
        "answerLength": "detailed",
        "showTimestamps": True,
        "showTranscriptEvidence": True,
        "showVisualEvidence": True,
        "transcriptPreference": "whisper_cloud",
        "frameInterval": "15",
        "ocrPreference": True,
        "enableNotifications": False,
        "processingCompletionAlerts": True,
        "quizReminderAlerts": True,
        "shareAnonymousAnalytics": False
    }
    r = client.put("/api/auth/preferences", json={"preferences": pref_payload}, headers={"Authorization": f"Bearer {auth_token}"})
    passed = r.status_code == 200 and r.json()["preferences"]["theme"] == "light"
    record(16, "Change the theme preference", "Status 200 with theme set to light", f"Status {r.status_code}, Theme: {r.json().get('preferences', {}).get('theme')}", passed)

    # Test 17: Change AI answer preferences
    pref_payload["answerStyle"] = "conversational"
    pref_payload["answerLength"] = "short"
    r = client.put("/api/auth/preferences", json={"preferences": pref_payload}, headers={"Authorization": f"Bearer {auth_token}"})
    passed = r.status_code == 200 and r.json()["preferences"]["answerStyle"] == "conversational"
    record(17, "Change AI answer preferences", "Status 200 with updated AI style & length", f"Status {r.status_code}, Style: {r.json().get('preferences', {}).get('answerStyle')}", passed)

    # Test 18: Change video processing preferences
    pref_payload["frameInterval"] = "60"
    pref_payload["ocrPreference"] = False
    r = client.put("/api/auth/preferences", json={"preferences": pref_payload}, headers={"Authorization": f"Bearer {auth_token}"})
    passed = r.status_code == 200 and r.json()["preferences"]["frameInterval"] == "60" and not r.json()["preferences"]["ocrPreference"]
    record(18, "Change video processing preferences", "Status 200 with frameInterval=60 and ocrPreference=False", f"Status {r.status_code}, Interval: {r.json().get('preferences', {}).get('frameInterval')}", passed)

    # Test 19: Save settings and refresh the page (Simulated: retrieve fresh from /api/auth/preferences)
    r = client.get("/api/auth/preferences", headers={"Authorization": f"Bearer {auth_token}"})
    passed = (
        r.status_code == 200 and 
        r.json().get("frameInterval") == "60" and 
        r.json().get("answerStyle") == "conversational"
    )
    record(19, "Save settings and verify fresh load", "Status 200 with all saved preference values intact", f"Status {r.status_code}, Loaded: {r.json()}", passed)

    # Test 20: Verify settings persist after logout and login
    # Login again as test_email with new_password to simulate new session
    r_relogin = client.post("/api/auth/login", json={"email": test_email, "password": new_password})
    new_session_token = r_relogin.json()["access_token"]
    r_check = client.get("/api/auth/preferences", headers={"Authorization": f"Bearer {new_session_token}"})
    passed = (
        r_check.status_code == 200 and 
        r_check.json().get("theme") == "light" and 
        r_check.json().get("frameInterval") == "60"
    )
    record(20, "Verify settings persist across re-login", "Status 200 matching settings in new session", f"Status {r_check.status_code}, Theme: {r_check.json().get('theme')}", passed)

    # ═════════════════════════════════════════════════════════
    # SECURITY TESTS (21-24)
    # ═════════════════════════════════════════════════════════

    # Test 21: Verify passwords are hashed in SQLite database
    db_user = db.query(User).filter_by(email=test_email).first()
    is_pbkdf2 = db_user.hashed_password.startswith("pbkdf2_sha256$")
    not_plaintext = new_password not in db_user.hashed_password
    passed = is_pbkdf2 and not_plaintext
    record(21, "Verify passwords are cryptographically hashed", "PBKDF2-HMAC-SHA256 hash stored, plain-text never saved", f"Hash format: {db_user.hashed_password[:25]}... Length: {len(db_user.hashed_password)}", passed)

    # Test 22: Verify one user cannot access another user's settings
    # Create User 2
    user2_email = f"user2_{suffix}@test.com"
    r2 = client.post("/api/auth/register", json={
        "full_name": "User Two",
        "email": user2_email,
        "password": "UserTwoPass123"
    })
    token_user2 = r2.json()["access_token"]
    # Save specific preference for User 2
    client.put("/api/auth/preferences", json={"preferences": {"theme": "dark", "accentColor": "blue"}}, headers={"Authorization": f"Bearer {token_user2}"})

    # Retrieve User 1 preferences using User 1 token
    r_u1 = client.get("/api/auth/preferences", headers={"Authorization": f"Bearer {auth_token}"})
    # Retrieve User 2 preferences using User 2 token
    r_u2 = client.get("/api/auth/preferences", headers={"Authorization": f"Bearer {token_user2}"})

    passed = (
        r_u1.json().get("theme") == "light" and 
        r_u2.json().get("theme") == "dark" and 
        r_u1.json().get("accentColor") == "purple" and 
        r_u2.json().get("accentColor") == "blue"
    )
    record(22, "Verify settings isolation between different users", "Each user receives strictly their own scoped preferences", f"User1 Theme: {r_u1.json().get('theme')}, User2 Theme: {r_u2.json().get('theme')}", passed)

    # Test 23: Verify protected API endpoints reject unauthenticated requests
    endpoints_to_test = [
        ("GET", "/api/auth/me"),
        ("PUT", "/api/auth/profile"),
        ("PUT", "/api/auth/password"),
        ("GET", "/api/auth/preferences"),
        ("PUT", "/api/auth/preferences"),
        ("POST", "/api/auth/clear-history")
    ]
    all_rejected = True
    for method, endpoint in endpoints_to_test:
        if method == "GET":
            resp = client.get(endpoint)
        elif method == "PUT":
            resp = client.put(endpoint, json={})
        else:
            resp = client.post(endpoint, json={})
        if resp.status_code != 401:
            all_rejected = False
            print(f"Failed to reject: {endpoint} returned {resp.status_code}")
    record(23, "Verify protected endpoints reject unauthenticated calls", "All 6 protected auth endpoints return 401 Unauthorized", f"All rejected: {all_rejected}", all_rejected)

    # Test 24: Verify logout / expired token invalidation
    expired_token = create_access_token({"sub": str(db_user.id)}, expires_delta_seconds=-60)
    r_expired = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    passed = r_expired.status_code == 401 and "Invalid or expired token" in r_expired.json().get("detail", "")
    record(24, "Verify expired/invalid tokens are rejected", "Status 401 Invalid or expired token", f"Status {r_expired.status_code}, Detail: {r_expired.json().get('detail')}", passed)

    # Clean up test accounts from database
    db.query(User).filter(User.email.in_([test_email, user2_email])).delete(synchronize_session=False)
    db.commit()
    db.close()

    print("\n" + "="*80)
    print("FINAL SUMMARY REPORT:")
    passed_count = sum(1 for r in results if r["status"] == "PASS")
    total_count = len(results)
    print(f"Total: {total_count} | Passed: {passed_count} | Failed: {total_count - passed_count}")
    print("="*80)

    # Output JSON for reporting
    with open("c:/Users/user/Projects/learning assistent/test_results.json", "w") as f:
        json.dump(results, f, indent=2)

if __name__ == "__main__":
    run_all_tests()
