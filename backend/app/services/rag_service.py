import json
import math
import logging
import re
from collections import Counter
from typing import List, Dict, Any, Optional
from sqlalchemy import bindparam, update
from sqlalchemy.orm import Session

from app.models.models import Video, Transcript, TranscriptChunk, VideoFrame, Conversation, Message
from app.services.ai_service import (
    MAX_RETRIEVAL_QUERIES,
    cloud_ai_service,
    is_video_wide_summary_request,
)
from app.utils.ffmpeg import format_seconds

logger = logging.getLogger(__name__)

_RETRIEVAL_STOP_WORDS = frozenset(
    "a an and are as at be been being both but by can could did do does for from had has "
    "have he her here him his how i if in into is it its may me might more most much must "
    "my no not of on or our she should than that the their them then there these they this "
    "those to was we were what when where which who why will with would you your".split()
)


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


def _retrieval_terms(text: str) -> List[str]:
    terms = []
    for term in re.findall(r"[a-z0-9]+", text.lower()):
        if len(term) < 3 or term in _RETRIEVAL_STOP_WORDS:
            continue
        if term.endswith("ies") and len(term) > 5:
            term = term[:-3] + "y"
        elif term.endswith("ing") and len(term) > 5:
            term = term[:-3]
        elif term.endswith("ed") and len(term) > 4:
            term = term[:-2]
            if term.endswith(("allocat", "chang", "stor")):
                term += "e"
        elif term.endswith("s") and not term.endswith("ss") and len(term) > 4:
            term = term[:-1]
        terms.append(term)
    return terms


def _lexical_relevance_scores(queries: List[str], chunks: List[Any]) -> List[List[float]]:
    document_terms = [set(_retrieval_terms(str(chunk.text or ""))) for chunk in chunks]
    document_frequency = Counter(
        term for terms in document_terms for term in terms
    )
    document_count = len(document_terms)
    scores = []
    for query in queries:
        query_terms = set(_retrieval_terms(query))
        query_scores = []
        for terms in document_terms:
            query_scores.append(
                sum(
                    (1.25 if term in {"lecture", "video"} else 1.0)
                    * math.log(
                        1
                        + (document_count - document_frequency[term] + 0.5)
                        / (document_frequency[term] + 0.5)
                    )
                    for term in query_terms.intersection(terms)
                )
            )
        scores.append(query_scores)
    return scores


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
    MAX_RETRIEVAL_CHUNKS = 5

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
        db: Session = None,
        search_queries: Optional[List[str]] = None,
        preserve_chronology: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Retrieves relevant chunks with batched semantic queries and per-query coverage.
        Uses existing persisted SQLite embeddings and cosine similarity.
        """
        # Ensure chunks exist for this video
        existing_chunks = (
            db.query(TranscriptChunk)
            .filter(TranscriptChunk.video_id == video_id)
            .order_by(TranscriptChunk.chunk_index.asc())
            .all()
        )
        logger.info(
            "RAG retrieval indexed chunks video_id=%s count=%s embedded=%s",
            video_id,
            len(existing_chunks),
            sum(bool(chunk.embedding) for chunk in existing_chunks),
        )
        if not existing_chunks:
            existing_chunks = cls.index_video_transcripts(video_id, db)
        logger.info(
            "RAG retrieval chunks ready video_id=%s total_indexed_chunks=%s",
            video_id,
            len(existing_chunks),
        )

        if not existing_chunks:
            logger.warning(
                "RAG retrieval stopped video_id=%s reason=no_indexed_chunks",
                video_id,
            )
            return []

        # Always include the standalone question, then deduplicate and bound facet queries.
        queries = []
        seen_queries = set()
        for candidate in [query] + (search_queries or []):
            if not isinstance(candidate, str):
                continue
            candidate = candidate.strip()
            if not candidate or candidate.casefold() in seen_queries:
                continue
            queries.append(candidate)
            seen_queries.add(candidate.casefold())
            if len(queries) >= MAX_RETRIEVAL_QUERIES:
                break

        if not queries:
            logger.warning(
                "RAG retrieval stopped video_id=%s reason=no_query_variants",
                video_id,
            )
            return []
        logger.info(
            "RAG retrieval query variants video_id=%s count=%s",
            video_id,
            len(queries),
        )

        # Batch embedding keeps multi-facet retrieval to one embedding API request.
        query_embeddings = cloud_ai_service.generate_embeddings(queries)
        if len(query_embeddings) != len(queries):
            logger.warning(
                "RAG retrieval stopped video_id=%s reason=query_embedding_count_mismatch "
                "indexed_chunks=%s expected_embeddings=%s received_embeddings=%s "
                "rejected_chunks=%s retained_chunks=0 top_similarity_scores=[]",
                video_id,
                len(existing_chunks),
                len(queries),
                len(query_embeddings),
                len(existing_chunks),
            )
            return []
        query_dimensions = sorted({
            len(embedding)
            for embedding in query_embeddings
            if isinstance(embedding, list)
        })
        logger.info(
            "RAG retrieval query embeddings video_id=%s vectors=%s dimensions=%s",
            video_id,
            len(query_embeddings),
            query_dimensions,
        )

        # Score each stored chunk against the standalone question and every search facet.
        scored_chunks = []
        valid_chunks = []
        valid_chunk_records = []
        stored_dimensions = set()
        dimension_mismatch_chunks = 0
        for chunk in existing_chunks:
            try:
                chunk_emb = json.loads(chunk.embedding) if chunk.embedding else []
            except (json.JSONDecodeError, TypeError):
                logger.warning(
                    "Skipping chunk video_id=%s chunk_id=%s reason=invalid_stored_embedding",
                    video_id,
                    chunk.id,
                )
                continue
            if not isinstance(chunk_emb, list) or not all(
                isinstance(value, (int, float)) for value in chunk_emb
            ):
                logger.warning(
                    "Skipping chunk video_id=%s chunk_id=%s reason=malformed_stored_embedding",
                    video_id,
                    chunk.id,
                )
                continue

            if chunk_emb:
                stored_dimensions.add(len(chunk_emb))
                if query_dimensions and len(chunk_emb) not in query_dimensions:
                    dimension_mismatch_chunks += 1
            similarities = [cosine_similarity(embedding, chunk_emb) for embedding in query_embeddings]
            best_similarity = max(similarities, default=0.0)
            chunk_result = {
                "chunk_id": chunk.id,
                "video_id": chunk.video_id,
                "chunk_index": chunk.chunk_index,
                "start_time": chunk.start_time,
                "end_time": chunk.end_time,
                "timestamp_formatted": chunk.timestamp_formatted,
                "text": chunk.text,
                "relevance_score": round(best_similarity, 4),
                "_query_similarities": similarities,
            }
            valid_chunks.append(chunk_result)
            valid_chunk_records.append(chunk)
            accepted = best_similarity >= cls.RETRIEVAL_RELEVANCE_THRESHOLD
            logger.debug(
                "RAG similarity decision video_id=%s chunk_id=%s score=%.4f "
                "threshold=%.4f accepted=%s",
                video_id,
                chunk.id,
                best_similarity,
                cls.RETRIEVAL_RELEVANCE_THRESHOLD,
                accepted,
            )
            if not accepted:
                continue
            scored_chunks.append(chunk_result)

        top_similarity_scores = [
            chunk["relevance_score"]
            for chunk in sorted(
                valid_chunks,
                key=lambda item: item["relevance_score"],
                reverse=True,
            )[:5]
        ]
        if dimension_mismatch_chunks:
            logger.warning(
                "RAG embedding dimensions mismatch video_id=%s query_dimensions=%s "
                "stored_dimensions=%s mismatched_chunks=%s",
                video_id,
                query_dimensions,
                sorted(stored_dimensions),
                dimension_mismatch_chunks,
            )

        lexical_fallback = False
        if not scored_chunks:
            lexical_scores = _lexical_relevance_scores(queries, valid_chunk_records)
            for chunk_index, chunk_result in enumerate(valid_chunks):
                query_scores = [scores[chunk_index] for scores in lexical_scores]
                lexical_score = max(query_scores, default=0.0)
                if lexical_score <= 0:
                    continue
                chunk_result["_query_lexical_scores"] = query_scores
                chunk_result["_lexical_score"] = lexical_score
                scored_chunks.append(chunk_result)
            if not scored_chunks:
                logger.info(
                    "RAG retrieval filtered all chunks video_id=%s indexed=%s "
                    "valid_embeddings=%s rejected_chunks=%s retained_chunks=0 "
                    "top_similarity_scores=%s semantic_threshold=%.4f lexical_matches=0",
                    video_id,
                    len(existing_chunks),
                    len(valid_chunks),
                    len(existing_chunks),
                    top_similarity_scores,
                    cls.RETRIEVAL_RELEVANCE_THRESHOLD,
                )
                return []
            lexical_fallback = True
            logger.info(
                "RAG retrieval lexical fallback video_id=%s matched_chunks=%s "
                "semantic_threshold=%.4f",
                video_id,
                len(scored_chunks),
                cls.RETRIEVAL_RELEVANCE_THRESHOLD,
            )

        # Reserve a result for each query facet where distinct relevant evidence exists.
        result_limit = min(
            max(3, top_k, min(len(query_embeddings), cls.MAX_RETRIEVAL_CHUNKS)),
            cls.MAX_RETRIEVAL_CHUNKS,
        )
        selected_indices = []
        selected_set = set()
        for query_index in range(len(query_embeddings)):
            query_scores_key = "_query_lexical_scores" if lexical_fallback else "_query_similarities"
            candidates = sorted(
                range(len(scored_chunks)),
                key=lambda index: (
                    scored_chunks[index][query_scores_key][query_index],
                    scored_chunks[index]["relevance_score"],
                ),
                reverse=True,
            )
            for index in candidates:
                query_score = scored_chunks[index][query_scores_key][query_index]
                if (
                    index not in selected_set
                    and (
                        query_score > 0
                        if lexical_fallback
                        else query_score >= cls.RETRIEVAL_RELEVANCE_THRESHOLD
                    )
                ):
                    selected_indices.append(index)
                    selected_set.add(index)
                    break
            if len(selected_indices) >= result_limit:
                break

        remaining_indices = sorted(
            (
                index
                for index in range(len(scored_chunks))
                if index not in selected_set
            ),
            key=lambda index: (
                scored_chunks[index]["_lexical_score"]
                if lexical_fallback
                else scored_chunks[index]["relevance_score"]
            ),
            reverse=True,
        )
        selected_indices.extend(remaining_indices[: result_limit - len(selected_indices)])

        results = [scored_chunks[index] for index in selected_indices]
        if preserve_chronology:
            results.sort(key=lambda chunk: (chunk["start_time"], chunk["chunk_index"]))
        elif lexical_fallback:
            results.sort(key=lambda chunk: chunk["_lexical_score"], reverse=True)
        else:
            results.sort(key=lambda chunk: chunk["relevance_score"], reverse=True)

        final_results = [
            {key: value for key, value in chunk.items() if not key.startswith("_")}
            for chunk in results
        ]
        semantic_matches = sum(
            chunk["relevance_score"] >= cls.RETRIEVAL_RELEVANCE_THRESHOLD
            for chunk in valid_chunks
        )
        logger.info(
            "RAG retrieval complete video_id=%s indexed=%s valid_embeddings=%s "
            "semantic_matches=%s semantic_rejected=%s retained_chunks=%s "
            "not_selected_chunks=%s top_similarity_scores=%s lexical_fallback=%s "
            "threshold=%.4f",
            video_id,
            len(existing_chunks),
            len(valid_chunks),
            semantic_matches,
            len(valid_chunks) - semantic_matches,
            len(final_results),
            len(existing_chunks) - len(final_results),
            top_similarity_scores,
            lexical_fallback,
            cls.RETRIEVAL_RELEVANCE_THRESHOLD,
        )
        return final_results

    @classmethod
    def retrieve_summary_chunks(cls, video_id: int, db: Session) -> List[Dict[str, Any]]:
        """Select chronological transcript samples spanning the full video for broad summaries."""
        chunks = (
            db.query(TranscriptChunk)
            .filter(TranscriptChunk.video_id == video_id)
            .order_by(TranscriptChunk.start_time.asc(), TranscriptChunk.chunk_index.asc())
            .all()
        )
        if not chunks:
            chunks = cls.index_video_transcripts(video_id, db)
        if not chunks:
            logger.warning(
                "RAG summary retrieval stopped video_id=%s reason=no_indexed_chunks "
                "retained_chunks=0 threshold=not_applicable",
                video_id,
            )
            return []

        indexed_count = len(chunks)
        limit = min(len(chunks), cls.MAX_RETRIEVAL_CHUNKS)
        if len(chunks) > limit:
            selected_indices = [
                round(index * (len(chunks) - 1) / (limit - 1))
                for index in range(limit)
            ]
            chunks = [chunks[index] for index in selected_indices]

        selected_chunks = [
            {
                "chunk_id": chunk.id,
                "video_id": chunk.video_id,
                "chunk_index": chunk.chunk_index,
                "start_time": chunk.start_time,
                "end_time": chunk.end_time,
                "timestamp_formatted": chunk.timestamp_formatted,
                "text": chunk.text,
            }
            for chunk in chunks
        ]
        logger.info(
            "RAG summary retrieval video_id=%s indexed=%s selected=%s limit=%s "
            "rejected_chunks=%s retained_chunks=%s top_similarity_scores=[] "
            "threshold=not_applicable chronological=true",
            video_id,
            indexed_count,
            len(selected_chunks),
            limit,
            indexed_count - len(selected_chunks),
            len(selected_chunks),
        )
        return selected_chunks

    @classmethod
    def retrieve_question_chunks(
        cls,
        video_id: int,
        question: str,
        retrieval_question: str,
        top_k: int,
        db: Session,
        search_queries: Optional[List[str]] = None,
        preserve_chronology: bool = False,
    ) -> List[Dict[str, Any]]:
        if is_video_wide_summary_request(question):
            logger.info(
                "RAG retrieval mode video_id=%s mode=video_summary",
                video_id,
            )
            return cls.retrieve_summary_chunks(video_id, db)
        logger.info(
            "RAG retrieval mode video_id=%s mode=semantic",
            video_id,
        )
        return cls.retrieve_relevant_chunks(
            video_id,
            retrieval_question,
            top_k=top_k,
            db=db,
            search_queries=search_queries,
            preserve_chronology=preserve_chronology,
        )

    @classmethod
    def index_video_frames(cls, video_id: int, db: Session) -> List[VideoFrame]:
        """
        Generates separate visual descriptions and OCR-aware retrieval embeddings.
        """
        frame_records = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .order_by(VideoFrame.timestamp.asc())
            .all()
        )
        if not frame_records:
            logger.info(f"No frames found for video {video_id} to index.")
            return []

        from pathlib import Path
        from concurrent.futures import ThreadPoolExecutor

        frames = [
            {
                "id": frame.id,
                "frame_index": frame.frame_index,
                "timestamp": frame.timestamp,
                "filename": frame.filename,
                "file_path": frame.file_path,
                "ocr_text": frame.ocr_text,
                "visual_description": frame.visual_description,
                "embedding": frame.embedding,
            }
            for frame in frame_records
        ]
        frames_to_describe = [
            frame for frame in frames
            if not frame["visual_description"] and Path(frame["file_path"]).exists()
        ]

        # 1. Generate visual descriptions in parallel (up to 4 workers)
        if frames_to_describe:
            def _describe(frame):
                try:
                    return frame["id"], cloud_ai_service.describe_frame(Path(frame["file_path"]))
                except Exception as desc_err:
                    logger.warning(f"Error describing frame {frame['id']}: {desc_err}")
                    return frame["id"], None

            with ThreadPoolExecutor(max_workers=4) as executor:
                desc_results = dict(executor.map(_describe, frames_to_describe))

            descriptions = {}
            for frame in frames_to_describe:
                desc = desc_results.get(frame["id"])
                if desc:
                    descriptions[frame["id"]] = desc
        else:
            descriptions = {}

        # Keep OCR separate in storage, while including a labeled copy for retrieval.
        frames_to_embed = [
            frame for frame in frames
            if (
                descriptions.get(frame["id"])
                or frame["visual_description"]
                or frame["ocr_text"]
            )
            and not frame["embedding"]
        ]
        embeddings = {}
        if frames_to_embed:
            try:
                texts = []
                for frame in frames_to_embed:
                    description = (
                        descriptions.get(frame["id"])
                        or frame["visual_description"]
                    )
                    evidence_parts = []
                    if description:
                        evidence_parts.append(
                            f"FRAME DESCRIPTION (AI-generated):\n{description}"
                        )
                    if frame["ocr_text"]:
                        evidence_parts.append(
                            "OCR TEXT (verbatim Tesseract output):\n"
                            f"{frame['ocr_text']}"
                        )
                    texts.append("\n\n".join(evidence_parts))
                embs = cloud_ai_service.generate_embeddings(texts)
                for frame, emb in zip(frames_to_embed, embs):
                    if emb and len(emb) > 0:
                        embeddings[frame["id"]] = json.dumps(emb)
            except Exception as emb_err:
                logger.warning(f"Error batch-embedding visual descriptions for video {video_id}: {emb_err}")

        frame_table = VideoFrame.__table__
        identity_filters = (
            frame_table.c.id == bindparam("_frame_id"),
            frame_table.c.video_id == bindparam("_video_id"),
            frame_table.c.frame_index == bindparam("_frame_index"),
            frame_table.c.timestamp == bindparam("_timestamp"),
            frame_table.c.filename == bindparam("_filename"),
            frame_table.c.file_path == bindparam("_file_path"),
        )

        def update_frame_field(field_name, values):
            if not values:
                return
            statement = update(frame_table).where(*identity_filters).values(
                **{field_name: bindparam("_value")}
            )
            parameters = []
            for frame in frames:
                value = values.get(frame["id"])
                if value is None:
                    continue
                parameters.append({
                    "_frame_id": frame["id"],
                    "_video_id": video_id,
                    "_frame_index": frame["frame_index"],
                    "_timestamp": frame["timestamp"],
                    "_filename": frame["filename"],
                    "_file_path": frame["file_path"],
                    "_value": value,
                })
            db.execute(
                statement,
                parameters,
            )

        update_frame_field("visual_description", descriptions)
        update_frame_field("embedding", embeddings)
        db.commit()
        indexed_frames = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .order_by(VideoFrame.timestamp.asc())
            .all()
        )
        logger.info(
            f"Indexed visual descriptions and embeddings for "
            f"{len(indexed_frames)} frames of video {video_id}."
        )
        return indexed_frames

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
        answer_style: str = "academic",
        answer_length: str = "medium",
        show_timestamps: bool = True,
        show_transcript_evidence: bool = True,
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

        question_interpretation = cloud_ai_service.interpret_question(
            question=question,
            video_title=video_title,
        )
        retrieval_question = question_interpretation.standalone_question

        # 1. Retrieve relevant transcript evidence across each interpreted search facet.
        evidence_chunks = cls.retrieve_question_chunks(
            video_id=video_id,
            question=question,
            retrieval_question=retrieval_question,
            top_k=top_k,
            db=db,
            search_queries=question_interpretation.search_queries,
            preserve_chronology=question_interpretation.chronological,
        )

        # 2. Retrieve top relevant visual frame evidence (threshold 0.50 ensures strict visual relevance)
        visual_matches = cls.retrieve_relevant_frames(
            video_id=video_id,
            query=retrieval_question,
            top_k=1,
            db=db,
            threshold=0.50,
        )
        best_visual = visual_matches[0] if visual_matches else None

        # 3. Generate grounded multimodal answer
        ai_res = cloud_ai_service.generate_rag_answer(
            question=question,
            video_title=video_title,
            evidence_chunks=evidence_chunks,
            visual_evidence=best_visual,
            answer_style=answer_style,
            answer_length=answer_length,
            show_timestamps=show_timestamps,
            show_transcript_evidence=show_transcript_evidence,
            retrieval_question=retrieval_question,
            question_parts=question_interpretation.question_parts,
        )

        found = ai_res.get("found_in_lecture", True)
        answer = ai_res.get("answer", "")
        explanation = ai_res.get("explanation", "")

        # Prefer the source verified and cited by answer generation over retrieval rank.
        if ai_res.get("primary_timestamp"):
            primary_ts = ai_res["primary_timestamp"]
            primary_evidence = ai_res.get("primary_evidence", "")
        elif best_visual:
            # Use formatted timestamp from visual frame
            primary_ts = best_visual.get("timestamp_formatted", format_seconds(best_visual.get("timestamp")))
            primary_evidence = best_visual.get("visual_description", "")
        elif evidence_chunks:
            primary_chunk = evidence_chunks[0]
            primary_ts = format_seconds(primary_chunk.get("start_time"))
            primary_evidence = primary_chunk.get("text", "")
        else:
            primary_ts = "Timestamp unavailable"
            primary_evidence = ""
        primary_start_time = ai_res.get("primary_start_time")
        primary_end_time = ai_res.get("primary_end_time")
        if primary_start_time is None and evidence_chunks:
            matching_chunk = next(
                (
                    chunk
                    for chunk in evidence_chunks
                    if primary_evidence
                    and primary_evidence in str(chunk.get("text", ""))
                ),
                evidence_chunks[0] if not ai_res.get("primary_timestamp") else None,
            )
            if matching_chunk:
                primary_start_time = matching_chunk.get("start_time")
                primary_end_time = matching_chunk.get("end_time")
        visual_explanation = ai_res.get("visual_explanation")

        # Refine visual description with AI's explanation if available
        if best_visual and visual_explanation:
            best_visual["visual_description"] = visual_explanation

        # Format only the transcript sources actually cited by the grounded answer.
        source_refs = []
        cited_sources = ai_res.get("evidence_sources")
        if isinstance(cited_sources, list) and found:
            for source in cited_sources:
                if source.get("chunk_id") is None:
                    continue
                source_refs.append({
                    **source,
                    "video_id": source.get("video_id") or video_id,
                    "video_title": video_title,
                })
        elif found:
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
        visual_evidence_verified = ai_res.get("visual_evidence_verified")
        if visual_evidence_verified is None:
            visual_evidence_verified = bool(visual_explanation)
        if found and best_visual and visual_evidence_verified:
            visual_result = {
                "frame_id": best_visual["frame_id"],
                "frame_index": best_visual["frame_index"],
                "video_id": best_visual.get("video_id") or video_id,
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
            "evidence": primary_evidence if found else "",
            "timestamp": primary_ts if found else "",
            "start_time": primary_start_time if found else None,
            "end_time": primary_end_time if found else None,
            "video_title": video_title,
            "sources": source_refs if found else [],
            "structured_evidence": structured_evidence,
            "found_in_lecture": found,
            "conversation_id": saved_conv_id,
            "message_id": saved_msg_id,
            "visual_evidence": visual_result
        }


rag_service = RAGService()
