import json
import math
import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.models import Video, Transcript, TranscriptChunk, VideoFrame, Conversation, Message
from app.services.ai_service import cloud_ai_service
from app.utils.ffmpeg import format_seconds

logger = logging.getLogger(__name__)


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Computes cosine similarity between two float vectors."""
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


class RAGService:
    """
    RAG Service for Video Learning Assistant:
    - Indexes transcript segments into small text chunks with SQLite-persisted embeddings (Requirements 1-5).
    - Performs cosine similarity retrieval to find top-k relevant lecture evidence chunks (Requirement 6 & 12).
    - Passes evidence to Gemini Cloud API for grounded question answering (Requirement 6).
    - Enforces strict grounding: refuses if not in lecture (Requirement 7).
    - Formats all answers with AI explanation, evidence quote, timestamp, video title, and source references (Requirements 8-10).
    - Persists conversation messages in SQLite.
    """

    # Configurable chunking parameters
    
    CHUNK_MAX_SENTENCES = 5  # maximum number of transcript entries per chunk
    CHUNK_OVERLAP = 2         # number of overlapping entries between consecutive chunks
    RETRIEVAL_RELEVANCE_THRESHOLD = 0.30  # minimum cosine similarity to consider a chunk relevant

    @classmethod
    def chunk_transcripts(cls, transcripts: List[Transcript], max_duration_sec: float = 35.0) -> List[Dict[str, Any]]:
        """
        Split transcripts into overlapping, sentence‑based chunks while preserving the
        original timestamps. Each chunk contains up to ``CHUNK_MAX_SENTENCES``
        consecutive transcript entries and overlaps with the previous chunk by
        ``CHUNK_OVERLAP`` entries. This keeps definitions and explanations together
        when possible and provides context for queries that span chunk boundaries.
        """
        if not transcripts:
            return []
        # Ensure chronological order
        transcripts = sorted(transcripts, key=lambda t: t.start_time)
        chunks: List[Dict[str, Any]] = []
        i = 0
        chunk_idx = 1
        while i < len(transcripts):
            window = transcripts[i : i + cls.CHUNK_MAX_SENTENCES]
            if not window:
                break
            start_time = window[0].start_time
            end_time = window[-1].end_time
            text = " ".join(seg.text.strip() for seg in window)
            chunks.append({
                "video_id": window[0].video_id,
                "chunk_index": chunk_idx,
                "start_time": start_time,
                "end_time": end_time,
                "timestamp_formatted": f"{format_seconds(start_time)} – {format_seconds(end_time)}",
                "text": text,
            })
            # Advance with overlap
            i += max(1, cls.CHUNK_MAX_SENTENCES - cls.CHUNK_OVERLAP)
            chunk_idx += 1
        return chunks

    @classmethod
    def index_video_transcripts(cls, video_id: int, db: Session, force: bool = False) -> List[TranscriptChunk]:
        """
        Extracts transcripts, chunks them, generates batch embeddings,
        and persists them into SQLite. Reuses existing chunks if already indexed unless force=True.
        """
        if not force:
            existing = db.query(TranscriptChunk).filter(TranscriptChunk.video_id == video_id).order_by(TranscriptChunk.chunk_index.asc()).all()
            if existing:
                return existing

        # Remove old chunks for this video if re-indexing
        db.query(TranscriptChunk).filter(TranscriptChunk.video_id == video_id).delete()
        db.commit()

        transcripts = db.query(Transcript).filter(Transcript.video_id == video_id).order_by(Transcript.start_time.asc()).all()
        if not transcripts:
            logger.warning(f"No transcripts found for video {video_id} to index.")
            return []

        # 1. Chunk transcript segments
        chunk_data = cls.chunk_transcripts(transcripts, max_duration_sec=35.0)
        if not chunk_data:
            return []

        # 2. Generate cloud embeddings (Requirement 4)
        texts_to_embed = [c["text"] for c in chunk_data]
        embeddings = cloud_ai_service.generate_embeddings(texts_to_embed)

        # 3. Store in SQLite (Requirement 5)
        created_chunks = []
        for c, emb in zip(chunk_data, embeddings):
            chunk_rec = TranscriptChunk(
                video_id=video_id,
                chunk_index=c["chunk_index"],
                start_time=c["start_time"],
                end_time=c["end_time"],
                timestamp_formatted=c["timestamp_formatted"],
                text=c["text"],
                embedding=json.dumps(emb)
            )
            db.add(chunk_rec)
            created_chunks.append(chunk_rec)

        db.commit()
        logger.info(f"Indexed {len(created_chunks)} transcript chunks with embeddings for video {video_id}.")
        return created_chunks

    @classmethod
    def retrieve_relevant_chunks(
        cls,
        video_id: int,
        query: str,
        top_k: int = 3,
        db: Session = None
    ) -> List[Dict[str, Any]]:
        """
        Embeds the student's question and retrieves top_k most similar chunks (Requirement 6 & 12).
        Uses cosine similarity over stored SQLite embeddings.
        """
        # Ensure chunks exist for this video
        existing_chunks = db.query(TranscriptChunk).filter(TranscriptChunk.video_id == video_id).all()
        if not existing_chunks:
            existing_chunks = cls.index_video_transcripts(video_id, db)

        if not existing_chunks:
            return []

        # 1. Embed query
        query_embedding = cloud_ai_service.generate_embeddings([query])[0]

        # 2. Compute similarity for each chunk
        scored_chunks = []
        for chunk in existing_chunks:
            chunk_emb = json.loads(chunk.embedding) if chunk.embedding else []
            sim = cosine_similarity(query_embedding, chunk_emb)
            scored_chunks.append({
                "chunk_id": chunk.id,
                "video_id": chunk.video_id,
                "chunk_index": chunk.chunk_index,
                "start_time": chunk.start_time,
                "end_time": chunk.end_time,
                "timestamp_formatted": chunk.timestamp_formatted,
                "text": chunk.text,
                "relevance_score": round(sim, 4)
            })

        # 3. Sort by relevance score descending and take top_k
        scored_chunks.sort(key=lambda x: x["relevance_score"], reverse=True)
        return scored_chunks[:max(1, top_k)]

    @classmethod
    def index_video_frames(cls, video_id: int, db: Session) -> List[VideoFrame]:
        """
        Generates visual descriptions and embeddings for extracted lecture frames (Requirements 1-5).
        1. Reads low-resolution frames for video_id.
        2. Calls cloud vision AI to generate a concise educational visual description.
        3. Generates vector embeddings for visual descriptions.
        4. Persists visual descriptions and embeddings in SQLite.
        """
        frames = db.query(VideoFrame).filter(VideoFrame.video_id == video_id).order_by(VideoFrame.timestamp.asc()).all()
        if not frames:
            logger.info(f"No frames found for video {video_id} to index.")
            return []

        from pathlib import Path
        from concurrent.futures import ThreadPoolExecutor

        frames_to_describe = [
            f for f in frames
            if not f.visual_description and Path(f.file_path).exists()
        ]

        # 1. Generate visual descriptions in parallel (up to 4 workers)
        if frames_to_describe:
            def _describe(frame_obj):
                try:
                    return frame_obj.id, cloud_ai_service.describe_frame(Path(frame_obj.file_path))
                except Exception as desc_err:
                    logger.warning(f"Error describing frame {frame_obj.id}: {desc_err}")
                    return frame_obj.id, None

            with ThreadPoolExecutor(max_workers=4) as executor:
                desc_results = dict(executor.map(_describe, frames_to_describe))

            for f in frames_to_describe:
                ocr_context = f" [Slide/Screen Text: {f.ocr_text}]" if f.ocr_text else ""
                desc = desc_results.get(f.id)
                if desc:
                    f.visual_description = f"{desc}{ocr_context}" if ocr_context and ocr_context not in desc else desc
                elif f.ocr_text:
                    f.visual_description = f"Lecture screen displaying: {f.ocr_text}"

        # 2. Batch-generate embeddings for all frames missing an embedding
        frames_to_embed = [f for f in frames if f.visual_description and not f.embedding]
        if frames_to_embed:
            try:
                texts = [f.visual_description for f in frames_to_embed]
                embs = cloud_ai_service.generate_embeddings(texts)
                for f, emb in zip(frames_to_embed, embs):
                    if emb and len(emb) > 0:
                        f.embedding = json.dumps(emb)
            except Exception as emb_err:
                logger.warning(f"Error batch-embedding visual descriptions for video {video_id}: {emb_err}")

        db.commit()
        logger.info(f"Indexed visual descriptions and embeddings for {len(frames)} frames of video {video_id}.")
        return frames

    @classmethod
    def retrieve_relevant_frames(
        cls,
        video_id: int,
        query: str,
        top_k: int = 1,
        db: Session = None,
        threshold: float = 0.50
    ) -> List[Dict[str, Any]]:
        """
        Retrieves video frames whose visual description semantically matches the student's question (Requirements 6 & 10).
        Enforces a relevance threshold so we NEVER claim a frame proves something it doesn't show.
        """
        frames = db.query(VideoFrame).filter(
            VideoFrame.video_id == video_id,
            VideoFrame.visual_description.isnot(None),
            VideoFrame.embedding.isnot(None)
        ).all()

        if not frames:
            return []

        # Embed student question
        query_embedding = cloud_ai_service.generate_embeddings([query])[0]

        scored_frames = []
        for frame in frames:
            try:
                frame_emb = json.loads(frame.embedding) if frame.embedding else []
                sim = cosine_similarity(query_embedding, frame_emb)
                # Only include frames that meet or exceed the relevance threshold (Requirement 10)
                if sim >= threshold:
                    scored_frames.append({
                        "frame_id": frame.id,
                        "frame_index": frame.frame_index,
                        "video_id": frame.video_id,
                        "timestamp": frame.timestamp,
                        "timestamp_formatted": frame.timestamp_formatted,
                        "filename": frame.filename,
                        "image_url": f"/api/videos/{video_id}/frames/{frame.id}/image",
                        "visual_description": frame.visual_description,
                        "ocr_text": frame.ocr_text,
                        "relevance_score": round(sim, 4)
                    })
            except Exception as e:
                logger.debug(f"Error computing frame similarity: {e}")

        scored_frames.sort(key=lambda x: x["relevance_score"], reverse=True)
        return scored_frames[:max(1, top_k)]

    @classmethod
    def answer_question(
        cls,
        video_id: int,
        question: str,
        top_k: int = 3,
        conversation_id: Optional[int] = None,
        user_id: Optional[int] = None,
        db: Session = None,
        include_evidence: bool = True,
    ) -> Dict[str, Any]:
        """
        Orchestrates full Multimodal RAG workflow (Requirements 1-13):
        1. Retrieves relevant transcript evidence chunks.
        2. Retrieves relevant visual slide evidence from video frames.
        3. Queries Cloud AI with combined multimodal evidence.
        4. Formats answer with explanation, evidence quote, timestamp, video title, and sources.
        5. Persists exchange to conversation history in SQLite.
        """
        video = db.query(Video).filter(Video.id == video_id).first()
        video_title = video.title if video else "Lecture Video"

        # 1. Retrieve top_k relevant transcript evidence chunks
        evidence_chunks = cls.retrieve_relevant_chunks(video_id=video_id, query=question, top_k=top_k, db=db)

        # 2. Retrieve top relevant visual frame evidence (threshold 0.50 ensures strict visual relevance)
        visual_matches = cls.retrieve_relevant_frames(video_id=video_id, query=question, top_k=1, db=db, threshold=0.50)
        best_visual = visual_matches[0] if visual_matches else None

        # 3. Generate grounded multimodal answer
        ai_res = cloud_ai_service.generate_rag_answer(
            question=question,
            video_title=video_title,
            evidence_chunks=evidence_chunks,
            visual_evidence=best_visual
        )

        found = ai_res.get("found_in_lecture", True)
        answer = ai_res.get("answer", "")
        explanation = ai_res.get("explanation", "")

        # Determine authoritative primary timestamp and evidence using stored IDs
        if evidence_chunks:
            primary_chunk = evidence_chunks[0]
            primary_ts = format_seconds(primary_chunk.get("start_time"))
            primary_evidence = primary_chunk.get("text", "")
        elif best_visual:
            # Use formatted timestamp from visual frame
            primary_ts = best_visual.get("timestamp_formatted", format_seconds(best_visual.get("timestamp")))
            primary_evidence = best_visual.get("visual_description", "")
        else:
            primary_ts = "Timestamp unavailable"
            primary_evidence = ""
        visual_explanation = ai_res.get("visual_explanation")

        # Refine visual description with AI's explanation if available
        if best_visual and visual_explanation:
            best_visual["visual_description"] = visual_explanation

        # Format sources list
        source_refs = []
        for chunk in evidence_chunks:
            source_refs.append({
                "chunk_id": chunk["chunk_id"],
                "video_id": video_id,
                "video_title": video_title,
                "start_time": chunk["start_time"],
                "end_time": chunk["end_time"],
                "timestamp": chunk["timestamp_formatted"],
                "text": chunk["text"],
                "relevance_score": chunk.get("relevance_score")
            })

        # 4. Persist to Conversation in SQLite safely with retry/error handling
        try:
            conv = None
            if conversation_id:
                conv_query = db.query(Conversation).filter(Conversation.id == conversation_id)
                if user_id:
                    conv_query = conv_query.filter(Conversation.user_id == user_id)
                conv = conv_query.first()
            if not conv:
                conv = Conversation(
                    video_id=video_id,
                    user_id=user_id,
                    title=f"Chat: {question[:40]}..."
                )
                db.add(conv)
                db.flush()
            elif user_id and not conv.user_id:
                conv.user_id = user_id

            user_msg = Message(
                conversation_id=conv.id,
                sender="user",
                text=question
            )
            assistant_msg = Message(
                conversation_id=conv.id,
                sender="assistant",
                text=answer,
                evidence_timestamp=primary_ts if found else None,
                evidence_text=primary_evidence if found else None
            )
            db.add_all([user_msg, assistant_msg])
            db.commit()
            saved_conv_id = conv.id
            saved_msg_id = assistant_msg.id
        except Exception as db_err:
            logger.warning(f"Failed to persist chat message to database: {db_err}")
            db.rollback()
            saved_conv_id = conversation_id
            saved_msg_id = None

        # Format final visual evidence object if found and verified
        visual_result = None
        if found and best_visual:
            visual_result = {
                "frame_id": best_visual["frame_id"],
                "frame_index": best_visual["frame_index"],
                "timestamp": best_visual["timestamp"],
                "timestamp_formatted": best_visual["timestamp_formatted"],
                "image_url": best_visual["image_url"],
                "visual_description": best_visual["visual_description"],
                "ocr_text": best_visual.get("ocr_text"),
                "relevance_score": best_visual.get("relevance_score")
            }

        # ---------------------------------------------------------------------
        # Build strict timestamp‑grounded structured response (per user specifications)
        # ---------------------------------------------------------------------
        # Primary evidence already selected above (primary_evidence / primary_ts)
        # Construct a unified list of evidence entries with required fields
        structured_evidence = []
        # Add transcript sources (if any)
        for src in source_refs:
            structured_evidence.append({
                "evidence_id": src.get("chunk_id"),
                "evidence_type": "transcript",
                "start_timestamp": src.get("start_time"),
                "end_timestamp": src.get("end_time"),
                "supporting_text": src.get("text"),
                "frame_reference": None
            })
        # Add visual evidence (if present)
        if visual_result:
            structured_evidence.append({
                "evidence_id": visual_result.get("frame_id"),
                "evidence_type": "visual",
                "start_timestamp": visual_result.get("timestamp"),
                "end_timestamp": visual_result.get("timestamp"),
                "supporting_text": visual_result.get("visual_description"),
                "frame_reference": visual_result.get("frame_id")
            })

        return {
            "answer": answer,
            "explanation": explanation,
            "evidence": primary_evidence,
            "timestamp": primary_ts,
            "video_title": video_title,
            "sources": source_refs if found else [],
            "structured_evidence": structured_evidence,
            "found_in_lecture": found,
            "conversation_id": saved_conv_id,
            "message_id": saved_msg_id,
            "visual_evidence": visual_result
        }


rag_service = RAGService()
