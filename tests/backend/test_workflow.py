"""
Complete Video Upload & Processing Workflow Test
"""
import os, sys, time, subprocess, shutil, logging
from pathlib import Path

# Suppress SQLAlchemy engine noise
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

sys.path.insert(0, str(Path(__file__).parent))

# Ensure clean database
from app.core.config import settings
db_file = Path(settings.DATABASE_URL.replace("sqlite:///", ""))
if db_file.exists():
    db_file.unlink()

from app.db.base import Base
from app.db.session import engine
Base.metadata.create_all(bind=engine)

from fastapi.testclient import TestClient
from app.main import app

# Force-flush prints
import functools
print = functools.partial(print, flush=True)


def find_ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def create_test_video(output_path: Path, duration_seconds: int = 65):
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("FFmpeg not found")
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", f"testsrc=duration={duration_seconds}:size=320x240:rate=10",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_seconds}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "40",
        "-c:a", "aac", "-b:a", "32k",
        "-pix_fmt", "yuv420p",
        str(output_path)
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed: {result.stderr.decode(errors='replace')[-300:]}")
    size_kb = output_path.stat().st_size / 1024
    print(f"  Created: {output_path.name} ({size_kb:.0f} KB, {duration_seconds}s)")


PASS = 0
FAIL = 0

def check(name, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        print(f"  ❌ {name} — {detail}")


def main():
    global PASS, FAIL
    print("=" * 60)
    print("VIDEO UPLOAD & PROCESSING WORKFLOW TEST")
    print("=" * 60)

    test_dir = Path(__file__).parent / "test_artifacts"
    test_dir.mkdir(exist_ok=True)

    # Use TestClient as context manager so lifespan runs properly
    with TestClient(app) as client:

        # ── 1: Health Check ──
        print("\n[1] Health Check")
        r = client.get("/api/health")
        check("GET /api/health returns 200", r.status_code == 200)
        data = r.json()
        check("Status is healthy", data.get("status") == "healthy")
        check("Max upload = 100 MB", data.get("max_upload_size_mb") == 100)

        # ── 2: Generate Synthetic Video ──
        print("\n[2] Generate Test Video (65s)")
        test_video = test_dir / "test_lecture.mp4"
        try:
            create_test_video(test_video, 65)
            check("Video file created", test_video.exists())
        except Exception as e:
            check("Video file created", False, str(e))
            return

        # ── 3: Upload Video ──
        print("\n[3] Upload Video")
        with open(test_video, "rb") as f:
            r = client.post(
                "/api/videos/upload",
                files={"file": ("test_lecture.mp4", f, "video/mp4")}
            )
        check("Upload returns 201", r.status_code == 201, f"Got {r.status_code}: {r.text[:200]}")
        if r.status_code != 201:
            return

        upload_data = r.json()
        video_id = upload_data["id"]
        check("Video ID assigned", video_id and video_id > 0)
        check("Title derived", "Test Lecture" in upload_data.get("title", ""))
        check("File size recorded", upload_data.get("file_size", 0) > 0)
        print(f"  ID={video_id}, Status={upload_data['status']}, Size={upload_data['file_size']} bytes")

        # ── 4: Check Processing Status ──
        # With sync BackgroundTasks + TestClient, processing runs before we get here
        print("\n[4] Check Processing Status")
        max_wait = 30
        start = time.time()
        final_status = None
        frames_count = 0

        while time.time() - start < max_wait:
            r = client.get(f"/api/videos/{video_id}/status")
            if r.status_code == 200:
                sd = r.json()
                final_status = sd["status"]
                frames_count = sd.get("frames_extracted", 0)
                if final_status in ("Completed", "Failed"):
                    break
            time.sleep(0.3)

        elapsed = time.time() - start
        print(f"  Status: {final_status} ({elapsed:.1f}s)")
        check("Processing completed", final_status == "Completed", f"Status={final_status}")

        if final_status == "Failed":
            print(f"  Error: {sd.get('error_message')}")
            # Continue tests anyway to see what else fails

        # ── 5: Verify Frames ──
        print("\n[5] Verify Extracted Frames")
        # 65s / 30s = frames at 0, 30, 60 => 3 frames minimum
        check("Frames >= 2", frames_count >= 2, f"Got {frames_count}")

        r = client.get(f"/api/videos/{video_id}/frames")
        check("Frames endpoint 200", r.status_code == 200)
        frames_list = r.json()
        check("Frames list matches", len(frames_list) == frames_count)

        if frames_list:
            f0 = frames_list[0]
            check("Has timestamp_formatted", "timestamp_formatted" in f0)
            check("Has image_url", bool(f0.get("image_url")))

            # Fetch actual frame image
            r = client.get(f0["image_url"])
            check("Frame image 200", r.status_code == 200)
            check("Frame is JPEG", r.headers.get("content-type", "").startswith("image/jpeg"))
            print(f"  Frame image: {len(r.content)} bytes")

        # ── 6: Verify Detail Endpoint ──
        print("\n[6] Video Detail (transcripts, notes, quiz, frames)")
        r = client.get(f"/api/videos/{video_id}")
        check("Detail endpoint 200", r.status_code == 200)
        detail = r.json()

        tx = detail.get("transcripts", [])
        notes = detail.get("notes", [])
        quizzes = detail.get("quizzes", [])
        frms = detail.get("frames", [])

        check("Transcripts generated", len(tx) >= 2, f"Got {len(tx)}")
        check("Notes generated", len(notes) >= 2, f"Got {len(notes)}")
        check("Quiz generated", len(quizzes) >= 1, f"Got {len(quizzes)}")
        check("Frames in detail", len(frms) >= 2, f"Got {len(frms)}")

        if tx:
            check("Transcript has text", len(tx[0].get("text", "")) > 10)

        # ── 7: Video Streaming ──
        print("\n[7] Video Streaming")
        r = client.get(f"/api/videos/{video_id}/stream")
        check("Stream 200", r.status_code == 200)
        check("Stream is video/*", "video" in r.headers.get("content-type", ""))

        # ── 8: List Endpoints ──
        print("\n[8] List Endpoints")
        r = client.get("/api/videos")
        check("GET /api/videos 200", r.status_code == 200)
        check("Video in list", any(v["id"] == video_id for v in r.json()))

        r = client.get("/api/notes")
        check("GET /api/notes 200", r.status_code == 200)

        r = client.get("/api/quizzes")
        check("GET /api/quizzes 200", r.status_code == 200)

        # ── 9: Reject Invalid Extension ──
        print("\n[9] Reject Invalid Extension")
        txt_path = test_dir / "bad.txt"
        txt_path.write_text("not a video")
        with open(txt_path, "rb") as f:
            r = client.post(
                "/api/videos/upload",
                files={"file": ("bad.txt", f, "text/plain")}
            )
        check("Rejects .txt with 400", r.status_code == 400, f"Got {r.status_code}")

        # ── 10: Reject Invalid MIME ──
        print("\n[10] Reject Invalid MIME")
        with open(txt_path, "rb") as f:
            r = client.post(
                "/api/videos/upload",
                files={"file": ("sneaky.mp4", f, "text/plain")}
            )
        check("Rejects bad MIME with 400", r.status_code == 400, f"Got {r.status_code}")

    # ── Cleanup ──
    print("\n[Cleanup]")
    shutil.rmtree(test_dir, ignore_errors=True)
    print("  Artifacts cleaned.")

    # ── Summary ──
    total = PASS + FAIL
    print("\n" + "=" * 60)
    print(f"RESULTS: {PASS}/{total} passed, {FAIL} failed")
    print("=" * 60)

    if FAIL > 0:
        sys.exit(1)
    else:
        print("All tests passed!")
        sys.exit(0)


if __name__ == "__main__":
    main()
