"""
Index Multimodal Video Frames with Visual Descriptions & Embeddings
===================================================================
1. Reads frames extracted for Video ID 2 (Python lecture)
2. Uses Gemini 3.5 Flash Vision to describe what is displayed on each slide
3. Stores descriptions in SQLite video_frames table
4. Generates embeddings using Gemini embedding API
5. Tests multimodal retrieval and answering
"""
import os
import sys
import json
import logging
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

os.environ["GEMINI_API_KEY"] = "AQ.Ab8RN6IggswTLaZTb8pGeKTdbBBM51xVehZ5YitMsl3Sn2u0ow"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("multimodal_indexing")

from app.db.session import SessionLocal
from app.models.models import Video, VideoFrame, TranscriptChunk
from app.services.rag_service import rag_service, cosine_similarity
from app.services.ai_service import cloud_ai_service


def main():
    db = SessionLocal()
    try:
        video = db.query(Video).filter(Video.id == 2).first()
        if not video:
            logger.error("Video 2 not found!")
            return

        logger.info(f"Indexing multimodal frames for Video 2: '{video.title}'")

        # 1. Index visual frames
        frames = rag_service.index_video_frames(video_id=2, db=db)
        logger.info(f"Total frames processed: {len(frames)}")

        for f in frames:
            desc_preview = (f.visual_description[:80] + "...") if f.visual_description else "None"
            has_emb = "Yes" if f.embedding else "No"
            logger.info(f"  Frame {f.frame_index} [{f.timestamp_formatted}]: Emb={has_emb} | {desc_preview}")

        # 2. Test multimodal retrieval with questions
        test_queries = [
            "What is Python?",
            "What are Python variables?",
            "What are the data types in Python?",
            "Explain Python operators.",
            "What topics are covered in this lecture?"
        ]

        logger.info("\n" + "="*70)
        logger.info("TESTING MULTIMODAL EVIDENCE RETRIEVAL & ANSWERING")
        logger.info("="*70)

        for q in test_queries:
            logger.info(f"\n--- QUESTION: {q} ---")
            res = rag_service.answer_question(
                video_id=2,
                question=q,
                top_k=3,
                db=db
            )

            logger.info(f"Answer: {res['answer']}")
            logger.info(f"Explanation: {res['explanation']}")
            logger.info(f"Primary Timestamp: {res['timestamp']}")
            logger.info(f"Primary Evidence Quote: {res['evidence']}")

            if res.get("visual_evidence"):
                v = res["visual_evidence"]
                logger.info(f"Visual Frame Attached: Frame #{v['frame_index']} at {v['timestamp_formatted']}")
                logger.info(f"Visual URL: {v['image_url']}")
                logger.info(f"Visual Match Score: {v.get('relevance_score')}")
                logger.info(f"Visual Description: {v['visual_description']}")
            else:
                logger.info("Visual Frame Attached: None (Transcript evidence used)")

            logger.info(f"Retrieved {len(res.get('sources', []))} transcript chunks:")
            for s in res.get("sources", []):
                logger.info(f"  [{s['timestamp']}] (score: {s.get('relevance_score')}): {s['text'][:90]}...")

        logger.info("\n" + "="*70)
        logger.info("MULTIMODAL RAG PIPELINE VERIFICATION COMPLETED SUCCESSFULLY!")
        logger.info("="*70)

    except Exception as e:
        logger.error(f"Error during multimodal indexing: {e}", exc_info=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
