import requests
import sys
import tempfile
import os

BASE_URL = "http://127.0.0.1:8000/api"

def test_health():
    print("\n--- 1. Testing GET /api/health ---")
    res = requests.get(f"{BASE_URL}/health")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    data = res.json()
    print("Health response:", data)
    assert data["status"] == "healthy"
    print("✓ Health endpoint OK")

def test_videos_list():
    print("\n--- 2. Testing GET /api/videos ---")
    res = requests.get(f"{BASE_URL}/videos")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    videos = res.json()
    print(f"Videos returned ({len(videos)}):", [v["title"] for v in videos])
    assert len(videos) > 0
    print("✓ GET /api/videos OK")

def test_notes():
    print("\n--- 3. Testing GET /api/notes ---")
    res = requests.get(f"{BASE_URL}/notes")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    notes = res.json()
    print(f"Notes returned ({len(notes)}):", [n["title"] for n in notes])
    assert len(notes) > 0
    print("✓ GET /api/notes OK")

def test_conversations():
    print("\n--- 4. Testing GET /api/conversations ---")
    res = requests.get(f"{BASE_URL}/conversations")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    convs = res.json()
    print(f"Conversations returned ({len(convs)}):", [c["title"] for c in convs])
    assert len(convs) > 0
    print("✓ GET /api/conversations OK")

def test_quizzes():
    print("\n--- 5. Testing GET /api/quizzes ---")
    res = requests.get(f"{BASE_URL}/quizzes")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    quizzes = res.json()
    print(f"Quizzes returned ({len(quizzes)}):", [q["question"] for q in quizzes])
    assert len(quizzes) > 0
    print("✓ GET /api/quizzes OK")

def test_upload_valid_video():
    print("\n--- 6. Testing POST /api/videos/upload (Valid Video) ---")
    # Create a small dummy mp4 file
    test_file_path = "test_lecture.mp4"
    with open(test_file_path, "wb") as f:
        f.write(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00isommp42" + b"A" * 1024 * 100) # ~100KB dummy mp4
    
    try:
        with open(test_file_path, "rb") as f:
            files = {"file": ("test_lecture.mp4", f, "video/mp4")}
            res = requests.post(f"{BASE_URL}/videos/upload", files=files)
        
        assert res.status_code == 201, f"Expected 201, got {res.status_code}: {res.text}"
        data = res.json()
        print("Upload successful:", data["title"], f"size: {data['file_size']} bytes")
        assert data["title"] == "Test Lecture"
        print("✓ POST /api/videos/upload OK")
    finally:
        if os.path.exists(test_file_path):
            os.remove(test_file_path)

def test_upload_invalid_type():
    print("\n--- 7. Testing POST /api/videos/upload (Invalid Extension .exe) ---")
    test_file_path = "malicious.exe"
    with open(test_file_path, "wb") as f:
        f.write(b"not a video")
    
    try:
        with open(test_file_path, "rb") as f:
            files = {"file": ("malicious.exe", f, "application/x-msdownload")}
            res = requests.post(f"{BASE_URL}/videos/upload", files=files)
        
        assert res.status_code == 400, f"Expected 400, got {res.status_code}"
        print("Rejected correctly:", res.json())
        print("✓ Validation rejected invalid extension OK")
    finally:
        if os.path.exists(test_file_path):
            os.remove(test_file_path)

if __name__ == "__main__":
    print("Running comprehensive test suite against FastAPI backend...")
    test_health()
    test_videos_list()
    test_notes()
    test_conversations()
    test_quizzes()
    test_upload_valid_video()
    test_upload_invalid_type()
    print("\n🎉 ALL BACKEND API ENDPOINTS PASSED SUCCESSFULLY!")

