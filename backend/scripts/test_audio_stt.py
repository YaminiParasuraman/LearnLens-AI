import os
import sys
import time
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from google import genai
from google.genai import types
from app.utils.ffmpeg import extract_audio, get_ffmpeg_binary
import subprocess

client = genai.Client(api_key="AQ.Ab8RN6IggswTLaZTb8pGeKTdbBBM51xVehZ5YitMsl3Sn2u0ow")

# Extract first 30s as a test mp3
video_path = backend_dir / "data" / "uploads" / "videoplayback (1).m4v"
test_audio = backend_dir / "data" / "test_sample_30s.mp3"

ffmpeg_bin = get_ffmpeg_binary()
cmd = [
    ffmpeg_bin, "-y",
    "-ss", "0", "-t", "30",
    "-i", str(video_path),
    "-vn", "-acodec", "libmp3lame", "-b:a", "64k", "-ar", "16000", "-ac", "1",
    str(test_audio)
]
subprocess.run(cmd, check=True)
print(f"Extracted 30s test audio: {test_audio.stat().st_size} bytes")

print("Uploading to Gemini Files API...")
uploaded = client.files.upload(file=str(test_audio))
print(f"Uploaded: {uploaded.name}, uri: {uploaded.uri}")

prompt = (
    "Transcribe this lecture audio. Return a JSON array of objects with "
    "'start_time', 'end_time', and 'text'. Return ONLY JSON."
)

models_to_test = ["gemini-2.5-flash", "gemini-3.8-flash"]

for m in models_to_test:
    t0 = time.time()
    try:
        print(f"Testing model {m} via generate_content...")
        resp = client.models.generate_content(
            model=m,
            contents=[uploaded, prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json")
        )
        print(f"[{m}] SUCCESS in {time.time()-t0:.2f}s:\n{resp.text[:200]}...")
        break
    except Exception as e:
        print(f"[{m}] FAILED in {time.time()-t0:.2f}s: {e}")
