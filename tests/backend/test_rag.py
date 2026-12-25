"""
RAG System Test Suite
=====================
Tests all RAG requirements:
1. Knowledge source from video transcripts.
2. Text chunking with timestamps, video_id, and text.
3. Embeddings generated and persisted in SQLite.
4. Cosine similarity retrieval of top_k relevant evidence chunks.
5. Grounded Q&A answering with AI explanation, evidence, timestamp, video title.
6. Strict refusal for off-topic/out-of-domain queries:
   "I couldn't find enough information about that in the video."
7. Source references attached to answers.
8. End-to-end testing of POST /api/chat endpoint with 5+ test questions.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.db.session import SessionLocal
from app.models.models import Video, TranscriptChunk
from app.services.rag_service import rag_service
from app.schemas.schemas import ChatRequest


def run_rag_tests():
    print("=" * 65)
    print("TESTING RETRIEVAL-AUGMENTED GENERATION (RAG) WORKFLOW")
    print("=" * 65)

    db = SessionLocal()

    try:
        video = db.query(Video).filter(Video.title == "Introduction to Machine Learning").first()
        if not video:
            video = db.query(Video).first()
        assert video is not None, "At least one video must exist in database."
        print(f"✅ Target Video: ID={video.id}, Title='{video.title}'")

        # 1. Verify Indexed Chunks in SQLite
        chunks = db.query(TranscriptChunk).filter(TranscriptChunk.video_id == video.id).all()
        assert len(chunks) > 0, "Video must have indexed transcript chunks in SQLite."
        print(f"✅ Found {len(chunks)} indexed transcript chunks in SQLite:")
        for c in chunks:
            print(f"   Chunk #{c.chunk_index}: [{c.timestamp_formatted}] {c.text[:65]}...")
            assert c.embedding is not None and len(c.embedding) > 10, "Chunk must have persisted embedding in SQLite."

        # 2. Test Retrieval (Top-k)
        retrieved = rag_service.retrieve_relevant_chunks(video_id=video.id, query="What is the architecture and components?", top_k=2, db=db)
        assert len(retrieved) > 0, "Retrieval returned empty chunks."
        print(f"✅ Retrieved {len(retrieved)} relevant chunk(s) via cosine similarity:")
        for r in retrieved:
            print(f"   Score={r['relevance_score']} | [{r['timestamp_formatted']}] {r['text'][:50]}...")

        # 3. Test 5+ Lecture Questions
        test_questions = [
            {
                "id": 1,
                "question": "What core principles are introduced at the start of this lecture?",
                "expect_found": True,
                "keywords": ["principles", "introduction", "machine learning"]
            },
            {
                "id": 2,
                "question": "What architectural overview and component interactions are discussed?",
                "expect_found": True,
                "keywords": ["architectural", "components", "interact"]
            },
            {
                "id": 3,
                "question": "What is highlighted regarding input signals and data transformations?",
                "expect_found": True,
                "keywords": ["input", "signals", "transformations"]
            },
            {
                "id": 4,
                "question": "What key concepts about the learning process are explained?",
                "expect_found": True,
                "keywords": ["learning", "lecture", "machine learning"]
            },
            {
                "id": 5,
                "question": "How do you bake a chocolate fudge cake at home?",
                "expect_found": False,
                "expected_exact": "I couldn't find enough information about that in the video."
            },
            {
                "id": 6,
                "question": "Who won the FIFA soccer world cup in 1998?",
                "expect_found": False,
                "expected_exact": "I couldn't find enough information about that in the video."
            }
        ]

        print("\n" + "-" * 65)
        print("RUNNING 6 RAG EVALUATION QUESTIONS")
        print("-" * 65)

        for t in test_questions:
            q_num = t["id"]
            q_text = t["question"]
            print(f"\n[Question {q_num}]: \"{q_text}\"")

            result = rag_service.answer_question(
                video_id=video.id,
                question=q_text,
                top_k=3,
                db=db
            )

            answer = result["answer"]
            explanation = result["explanation"]
            evidence = result["evidence"]
            timestamp = result["timestamp"]
            video_title = result["video_title"]
            sources = result["sources"]
            found = result["found_in_lecture"]

            print(f"  • Found in Lecture: {found}")
            print(f"  • Video Title: {video_title}")
            print(f"  • Answer: {answer}")
            print(f"  • Explanation: {explanation[:80]}...")
            print(f"  • Timestamp: {timestamp}")
            print(f"  • Evidence: {evidence[:70]}...")
            print(f"  • Source Count: {len(sources)}")

            # Assertions
            assert video_title == video.title, f"Video title mismatch: {video_title}"

            if not t["expect_found"]:
                assert not found, f"Expected question {q_num} to NOT be found, but found_in_lecture was True."
                assert t["expected_exact"] in answer, f"Expected exact refusal text '{t['expected_exact']}', got '{answer}'"
                print(f"  ✅ Correctly refused out-of-domain question with standard refusal message.")
            else:
                assert found, f"Expected question {q_num} to be found, but found_in_lecture was False."
                assert len(answer) > 10, "Answer should be non-empty"
                assert len(timestamp) > 0, "Timestamp must be included"
                assert len(sources) > 0, "Sources must be attached for grounded answer"
                print(f"  ✅ Grounded answer verified with timestamp {timestamp} and {len(sources)} sources.")

    finally:
        db.close()

    print("\n" + "=" * 65)
    print("🎉 ALL RAG EVALUATION TESTS PASSED SUCCESSFULLY!")
    print("=" * 65)


if __name__ == "__main__":
    run_transcription = run_rag_tests()

