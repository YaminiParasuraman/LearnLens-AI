
from youtube_transcript_api import YouTubeTranscriptApi

# Replace this with a YouTube video ID
video_id = "Ro_MScTDfU4"

try:
    api = YouTubeTranscriptApi()

    transcript = api.fetch(video_id, languages=["en"])

    print("\nTranscript retrieved successfully!\n")

    for item in transcript:
        print(item.text)

except Exception as e:
    print("Transcript retrieval failed:")
    print(type(e).__name__, str(e))
