"""
End-to-End Direct Test for POST /api/chat & RAG Endpoints
"""
import asyncio
import sys
from pathlib import Path
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).parent))

from app.db.session import SessionLocal
from app.api.endpoints import chat_with_lecture, get_video_chunks
from app.schemas.schemas import ChatRequest


def run_chat_endpoint_tests():
    print("=" * 65)
    print("TESTING POST /api/chat & /api/videos/{id}/chunks ENDPOINT LOGIC")
    print("=" * 65)

    db = SessionLocal()

    try:
        # 1. Test GET /api/videos/1/chunks
        chunks = asyncio.run(get_video_chunks(video_id=1, db=db))
        print(f"GET /api/videos/1/chunks: Retrieved {len(chunks)} chunks.")
        assert len(chunks) > 0, "Video 1 must have chunks"
        for c in chunks:
            assert hasattr(c, "text") and hasattr(c, "timestamp_formatted")
        print(f"✅ Chunk endpoint returned {len(chunks)} chunks correctly.")

        # 2. Test In-Domain Question via chat_with_lecture (Requirement 6, 8, 9, 10, 12)
        req1 = ChatRequest(
            video_id=1,
            question="What is the primary topic of this lecture?",
            top_k=3
        )
        res1 = asyncio.run(chat_with_lecture(request=req1, db=db))
        print(f"\nPOST /api/chat (in-domain question):")
        print(f"  • Answer: {res1['answer']}")
        print(f"  • Explanation: {res1['explanation'][:80]}...")
        print(f"  • Timestamp: {res1['timestamp']}")
        print(f"  • Evidence: {res1['evidence'][:65]}...")
        print(f"  • Video Title: {res1['video_title']}")
        print(f"  • Found in lecture: {res1['found_in_lecture']}")
        print(f"  • Source references count: {len(res1['sources'])}")

        assert res1["found_in_lecture"] is True
        assert len(res1["answer"]) > 5
        assert len(res1["timestamp"]) > 0
        assert res1["video_title"] == "Introduction to Machine Learning"
        assert len(res1["sources"]) > 0
        print("✅ In-domain question successfully returned grounded response with evidence and sources.")

        # 3. Test Out-of-Domain Question (Requirement 7)
        req2 = ChatRequest(
            video_id=1,
            question="How do you bake a chocolate fudge cake at home?",
            top_k=3
        )
        res2 = asyncio.run(chat_with_lecture(request=req2, db=db))
        print(f"\nPOST /api/chat (out-of-domain question):")
        print(f"  • Answer: {res2['answer']}")
        print(f"  • Found in lecture: {res2['found_in_lecture']}")

        assert res2["found_in_lecture"] is False
        assert res2["answer"] == "This information was not found in the uploaded lecture."
        print("✅ Out-of-domain question correctly refused with exact required message.")

        # 4. Test Invalid Video ID -> HTTPException 404
        req_404 = ChatRequest(video_id=99999, question="Hello?")
        try:
            asyncio.run(chat_with_lecture(request=req_404, db=db))
            assert False, "Expected 404 HTTPException"
        except HTTPException as e:
            assert e.status_code == 404
            print("\n✅ Non-existent video correctly raised 404 HTTPException.")

        # 5. Test Empty Question -> HTTPException 400
        req_400 = ChatRequest(video_id=1, question="   ")
        try:
            asyncio.run(chat_with_lecture(request=req_400, db=db))
            assert False, "Expected 400 HTTPException"
        except HTTPException as e:
            assert e.status_code == 400
            print("✅ Empty question correctly raised 400 HTTPException.")

    finally:
        db.close()

    print("\n" + "=" * 65)
    print("🎉 ALL ENDPOINT TESTS PASSED COMPLETELY!")
    print("=" * 65)


if __name__ == "__main__":
    run_chat_endpoint_tests()
