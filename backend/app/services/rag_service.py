import json
import math
import logging
import re
from collections import Counter
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Video, Transcript, TranscriptChunk, VideoFrame, Conversation, Message
from app.services.ai_service import (
    MAX_RETRIEVAL_QUERIES,
    cloud_ai_service,
    is_video_wide_summary_request,
)
from app.services.embedding_service import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    deserialize_embedding,
    embedding_service,
    serialize_embedding,
)
from app.services.local_frame_description import describe_educational_frame
from app.utils.ffmpeg import format_seconds
from app.utils.frame_paths import resolve_frame_image_path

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


def _frame_embedding_text(frame: VideoFrame) -> str:
    parts = []
    if frame.visual_description and frame.visual_description.strip():
        parts.append(f"Visual description: {frame.visual_description.strip()}")
    if frame.ocr_text and frame.ocr_text.strip():
        parts.append(f"Educational slide text: {frame.ocr_text.strip()}")
    return "\n".join(parts)


def _aggregate_resource_status(statuses: List[str]) -> str:
    if not statuses:
        return "skipped"
    if any(status in ("pending", "processing") for status in statuses):
        return "processing"
    failed = sum(status == "failed" for status in statuses)
    if failed:
        return "partial" if failed < len(statuses) else "failed"
    return "ready" if any(status == "ready" for status in statuses) else "skipped"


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
    - Passes evidence to Groq for grounded question answering (Requirement 6).
    - Enforces strict grounding: refuses if not in lecture (Requirement 7).
    - Formats all answers with AI explanation, evidence quote, timestamp, video title, and source references (Requirements 8-10).
    - Persists conversation messages in SQLite.
    """

    # Configurable chunking parameters
    
    CHUNK_MAX_SENTENCES = 5  # maximum number of transcript entries per chunk
    CHUNK_OVERLAP = 2         # number of overlapping entries between consecutive chunks
    RETRIEVAL_RELEVANCE_THRESHOLD = 0.30  # minimum cosine similarity to consider a chunk relevant
    MAX_RETRIEVAL_CHUNKS = 8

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
        Reuses current model vectors and safely re-embeds legacy or stale chunks.
        """
        transcripts = db.query(Transcript).filter(Transcript.video_id == video_id).order_by(Transcript.start_time.asc()).all()
        if not transcripts:
            logger.warning(f"No transcripts found for video {video_id} to index.")
            return []

        chunk_data = cls.chunk_transcripts(transcripts, max_duration_sec=35.0)
        if not chunk_data:
            return []

        existing = (
            db.query(TranscriptChunk)
            .filter(TranscriptChunk.video_id == video_id)
            .order_by(TranscriptChunk.chunk_index.asc())
            .all()
        )
        by_index = {chunk.chunk_index: chunk for chunk in existing}
        needs_reindex = force or len(existing) != len(chunk_data)
        if not needs_reindex:
            for item in chunk_data:
                row = by_index.get(item["chunk_index"])
                if (
                    row is None
                    or row.text != item["text"]
                    or deserialize_embedding(row.embedding, row.text) is None
                ):
                    needs_reindex = True
                    break

        if not needs_reindex:
            for chunk in existing:
                chunk.embedding_status = "ready"
                chunk.embedding_error = None
        else:
            try:
                embeddings = embedding_service.generate_embeddings(
                    [item["text"] for item in chunk_data]
                )
                if len(embeddings) != len(chunk_data):
                    raise RuntimeError("The embedding model returned an unexpected result count.")
            except Exception as error:
                for chunk in existing:
                    if force or deserialize_embedding(chunk.embedding, chunk.text) is None:
                        chunk.embedding_status = "failed"
                        chunk.embedding_error = str(error)
                video = db.query(Video).filter(Video.id == video_id).first()
                if video:
                    video.embedding_status = "failed"
                    video.embedding_error = str(error)
                db.commit()
                raise

            for item, vector in zip(chunk_data, embeddings):
                row = by_index.get(item["chunk_index"])
                if row is None:
                    row = TranscriptChunk(video_id=video_id, chunk_index=item["chunk_index"])
                    db.add(row)
                row.start_time = item["start_time"]
                row.end_time = item["end_time"]
                row.timestamp_formatted = item["timestamp_formatted"]
                row.text = item["text"]
                row.embedding = serialize_embedding(vector, item["text"])
                row.embedding_status = "ready"
                row.embedding_error = None
            current_indices = {item["chunk_index"] for item in chunk_data}
            for row in existing:
                if row.chunk_index not in current_indices:
                    db.delete(row)

        video = db.query(Video).filter(Video.id == video_id).first()
        if video:
            video.embedding_status = "ready"
            video.embedding_error = None
        db.commit()
        result = (
            db.query(TranscriptChunk)
            .filter(TranscriptChunk.video_id == video_id)
            .order_by(TranscriptChunk.chunk_index.asc())
            .all()
        )
        logger.info(
            "Indexed transcript chunks video_id=%s count=%s model=%s reembedded=%s",
            video_id,
            len(result),
            EMBEDDING_MODEL,
            needs_reindex,
        )
        return result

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
        if not existing_chunks or any(
            deserialize_embedding(chunk.embedding, chunk.text) is None
            for chunk in existing_chunks
        ):
            if not existing_chunks:
                logger.info(
                    "RAG transcript retrieval video_id=%s chunks_available=0 "
                    "reason=no_transcript_chunks",
                    video_id,
                )
            else:
                invalid_count = sum(
                    deserialize_embedding(chunk.embedding, chunk.text) is None
                    for chunk in existing_chunks
                )
                logger.warning(
                    "RAG transcript retrieval video_id=%s chunks_available=%s "
                    "invalid_or_missing_embeddings=%s action=reindex",
                    video_id,
                    len(existing_chunks),
                    invalid_count,
                )
            existing_chunks = cls.index_video_transcripts(video_id, db)
        logger.info(
            "RAG retrieval indexed chunks video_id=%s count=%s embedded=%s",
            video_id,
            len(existing_chunks),
            sum(bool(chunk.embedding) for chunk in existing_chunks),
        )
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
        logger.info(
            "RAG retrieval configuration video_id=%s embedding_model=%s "
            "expected_dimensions=%s",
            video_id,
            EMBEDDING_MODEL,
            EMBEDDING_DIMENSION,
        )

        # Batch embedding keeps multi-facet retrieval to one embedding API request.
        query_embeddings = embedding_service.generate_embeddings(queries)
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
                chunk_emb = deserialize_embedding(chunk.embedding, chunk.text)
            except (json.JSONDecodeError, TypeError):
                logger.warning(
                    "Skipping chunk video_id=%s chunk_id=%s reason=invalid_stored_embedding",
                    video_id,
                    chunk.id,
                )
                continue
            if chunk_emb is None:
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
    def index_video_frames(
        cls,
        video_id: int,
        db: Session,
        retry_failed: bool = False,
    ) -> List[VideoFrame]:
        """Create local, OCR-grounded frame descriptions and current-model vectors."""
        frame_records = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .order_by(VideoFrame.timestamp.asc())
            .all()
        )
        if not frame_records:
            logger.info(f"No frames found for video {video_id} to index.")
            return []

        video = db.query(Video).filter(Video.id == video_id).first()
        owner_user_id = video.owner_user_id if video else None
        from app.services.ocr_service import ocr_service

        for frame in frame_records:
            frame_path = resolve_frame_image_path(
                frame.file_path,
                frame.filename,
                video_id,
                owner_user_id,
            )
            if frame_path is None:
                has_description = bool(
                    frame.visual_description and frame.visual_description.strip()
                )
                has_ocr_text = bool(frame.ocr_text and frame.ocr_text.strip())
                if has_description:
                    frame.description_status = "ready"
                    frame.description_error = None
                elif not has_ocr_text:
                    frame.description_status = "failed"
                    frame.description_error = "The stored frame image is missing."
                else:
                    frame.description_status = "skipped"
                    frame.description_error = None
                if has_ocr_text:
                    frame.ocr_status = "ready"
                    frame.ocr_error = None
                frame.embedding_status = (
                    "pending" if has_description or has_ocr_text else "skipped"
                )
                frame.embedding_error = None
                continue

            if frame.ocr_text and frame.ocr_text.strip():
                frame.ocr_status = "ready"
                frame.ocr_error = None
            elif frame.ocr_status in ("pending", "processing") or (
                frame.ocr_status == "failed" and retry_failed
            ):
                if not ocr_service.is_available:
                    frame.ocr_status = "skipped"
                    frame.ocr_error = None
                else:
                    frame.ocr_status = "processing"
                    db.commit()
                    try:
                        frame.ocr_text = ocr_service.extract_text_from_frame(
                            frame_path,
                            raise_errors=True,
                        )
                        frame.ocr_status = "ready" if frame.ocr_text else "skipped"
                        frame.ocr_error = None
                    except Exception as error:
                        frame.ocr_status = "failed"
                        frame.ocr_error = str(error)
                        logger.warning(
                            "OCR failed for video=%s frame_id=%s error_type=%s",
                            video_id,
                            frame.id,
                            type(error).__name__,
                        )

            if frame.visual_description and frame.visual_description.strip():
                frame.description_status = "ready"
                frame.description_error = None
            elif frame.description_status == "failed" and not retry_failed:
                continue
            elif frame.description_status in ("pending", "processing") or (
                frame.description_status == "failed" and retry_failed
            ):
                try:
                    frame.visual_description = describe_educational_frame(
                        frame_path,
                        frame.ocr_text,
                    )
                    frame.description_status = (
                        "ready" if frame.visual_description else "skipped"
                    )
                    frame.description_error = None
                except Exception as error:
                    frame.visual_description = None
                    frame.description_status = "failed"
                    frame.description_error = str(error)
                    logger.warning(
                        "Local frame description failed video=%s frame_id=%s error_type=%s",
                        video_id,
                        frame.id,
                        type(error).__name__,
                    )

        with db.no_autoflush:
            current_frames = (
                db.query(VideoFrame)
                .filter(VideoFrame.video_id == video_id)
                .order_by(VideoFrame.timestamp.asc())
                .all()
            )
        current_frame_ids = {frame.id for frame in current_frames}
        for frame in frame_records:
            if frame.id not in current_frame_ids:
                db.expunge(frame)
        frame_records = current_frames

        frames_to_embed = []
        for frame in frame_records:
            text = _frame_embedding_text(frame)
            if not text.strip():
                frame.embedding_status = "skipped"
                frame.embedding_error = None
                continue
            if deserialize_embedding(frame.embedding, text) is not None:
                frame.embedding_status = "ready"
                frame.embedding_error = None
                continue
            if frame.embedding_status == "failed" and not retry_failed:
                continue
            frames_to_embed.append((frame, text))

        batch_size = max(1, int(settings.EMBEDDING_BATCH_SIZE))
        for start in range(0, len(frames_to_embed), batch_size):
            batch = frames_to_embed[start : start + batch_size]
            try:
                vectors = embedding_service.generate_embeddings(
                    [text for _, text in batch]
                )
                if len(vectors) != len(batch):
                    raise RuntimeError(
                        "The embedding model returned an unexpected result count."
                    )
                for (frame, _), vector in zip(batch, vectors):
                    frame.embedding = serialize_embedding(
                        vector,
                        _frame_embedding_text(frame),
                    )
                    frame.embedding_status = "ready"
                    frame.embedding_error = None
            except Exception as error:
                for frame, _ in batch:
                    frame.embedding_status = "failed"
                    frame.embedding_error = str(error)
                logger.warning(
                    "Local frame embedding failed video_id=%s batch_size=%s error_type=%s",
                    video_id,
                    len(batch),
                    type(error).__name__,
                )

        if video:
            video.ocr_status = _aggregate_resource_status(
                [frame.ocr_status for frame in frame_records]
            )
            video.ocr_error = (
                "; ".join(
                    f"frame {frame.frame_index}: {frame.ocr_error}"
                    for frame in frame_records
                    if frame.ocr_status == "failed" and frame.ocr_error
                )
                or None
            )
            video.description_status = _aggregate_resource_status(
                [frame.description_status for frame in frame_records]
            )
            video.description_error = (
                "; ".join(
                    f"frame {frame.frame_index}: {frame.description_error}"
                    for frame in frame_records
                    if frame.description_status == "failed"
                    and frame.description_error
                )
                or None
            )
        db.commit()
        indexed_frames = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .order_by(VideoFrame.timestamp.asc())
            .all()
        )
        logger.info(
            "Indexed local frame resources video_id=%s frames=%s model=%s",
            video_id,
            len(indexed_frames),
            EMBEDDING_MODEL,
        )
        return indexed_frames

    @classmethod
    def retrieve_relevant_frames(
        cls,
        video_id: int,
        query: str,
        top_k: int = 1,
        db: Session = None,
        threshold: float = 0.35
    ) -> List[Dict[str, Any]]:
        """
        Retrieves video frames whose visual description semantically matches the student's question (Requirements 6 & 10).
        Enforces a relevance threshold so we NEVER claim a frame proves something it doesn't show.
        """
        all_frames = (
            db.query(VideoFrame)
            .filter(VideoFrame.video_id == video_id)
            .order_by(VideoFrame.timestamp.asc())
            .all()
        )
        if not all_frames:
            logger.info(
                "RAG frame retrieval video_id=%s frames_available=0 frames_retrieved=0 "
                "reason=no_frame_records",
                video_id,
            )
            return []

        searchable_frames = [
            frame for frame in all_frames if _frame_embedding_text(frame).strip()
        ]
        video = db.query(Video).filter(Video.id == video_id).first()
        owner_user_id = video.owner_user_id if video else None
        ocr_frames = sum(bool(frame.ocr_text and frame.ocr_text.strip()) for frame in all_frames)
        missing_image_frames = sum(
            resolve_frame_image_path(
                frame.file_path,
                frame.filename,
                video_id,
                owner_user_id,
            )
            is None
            for frame in all_frames
        )
        if not searchable_frames:
            logger.info(
                "RAG frame retrieval video_id=%s frames_available=%s "
                "ocr_evidence_available=%s frames_retrieved=0 reason=no_stored_frame_text",
                video_id,
                len(all_frames),
                ocr_frames,
            )
            return []

        stale_frames = [
            frame for frame in searchable_frames
            if deserialize_embedding(
                frame.embedding,
                _frame_embedding_text(frame),
            ) is None
        ]
        if stale_frames:
            logger.info(
                "RAG frame embeddings stale video_id=%s searchable_frames=%s "
                "invalid_or_missing_embeddings=%s model=%s action=reindex",
                video_id,
                len(searchable_frames),
                len(stale_frames),
                EMBEDDING_MODEL,
            )
            cls.index_video_frames(video_id, db)
            all_frames = (
                db.query(VideoFrame)
                .filter(VideoFrame.video_id == video_id)
                .order_by(VideoFrame.timestamp.asc())
                .all()
            )
            searchable_frames = [
                frame for frame in all_frames if _frame_embedding_text(frame).strip()
            ]

        frames = [
            frame for frame in searchable_frames
            if deserialize_embedding(
                frame.embedding,
                _frame_embedding_text(frame),
            ) is not None
        ]
        scored_frames = []
        if frames:
            try:
                query_embeddings = embedding_service.generate_embeddings([query])
                if len(query_embeddings) != 1:
                    raise RuntimeError(
                        "The embedding model returned an unexpected query result count."
                    )
                query_embedding = query_embeddings[0]
            except Exception:
                logger.exception(
                    "RAG frame retrieval query embedding failed video_id=%s "
                    "model=%s searchable_frames=%s",
                    video_id,
                    EMBEDDING_MODEL,
                    len(searchable_frames),
                )
                raise
            for frame in frames:
                frame_emb = deserialize_embedding(
                    frame.embedding,
                    _frame_embedding_text(frame),
                )
                if frame_emb is None:
                    continue
                sim = cosine_similarity(query_embedding, frame_emb)
                if sim >= threshold:
                    scored_frames.append({
                        "frame_id": frame.id,
                        "frame_index": frame.frame_index,
                        "video_id": frame.video_id,
                        "timestamp": frame.timestamp,
                        "timestamp_formatted": frame.timestamp_formatted,
                        "filename": frame.filename,
                        "image_url": f"/api/videos/{frame.video_id}/frames/{frame.id}/image",
                        "visual_description": frame.visual_description,
                        "ocr_text": frame.ocr_text,
                        "relevance_score": round(sim, 4)
                    })

        retrieval_method = "semantic"
        if not scored_frames:
            query_terms = set(_retrieval_terms(query))
            if query_terms:
                for frame in searchable_frames:
                    frame_terms = set(_retrieval_terms(_frame_embedding_text(frame)))
                    overlap = len(query_terms & frame_terms)
                    lexical_score = overlap / max(1, min(len(query_terms), len(frame_terms)))
                    if lexical_score >= threshold:
                        scored_frames.append({
                            "frame_id": frame.id,
                            "frame_index": frame.frame_index,
                            "video_id": frame.video_id,
                            "timestamp": frame.timestamp,
                            "timestamp_formatted": frame.timestamp_formatted,
                            "filename": frame.filename,
                            "image_url": f"/api/videos/{frame.video_id}/frames/{frame.id}/image",
                            "visual_description": frame.visual_description,
                            "ocr_text": frame.ocr_text,
                            "relevance_score": round(lexical_score, 4),
                        })
                retrieval_method = "lexical_fallback"

        scored_frames.sort(key=lambda x: x["relevance_score"], reverse=True)
        results = scored_frames[:max(1, top_k)]
        logger.info(
            "RAG frame retrieval video_id=%s frames_available=%s searchable_frames=%s "
            "frames_with_embeddings=%s ocr_evidence_available=%s missing_image_files=%s "
            "frames_retrieved=%s method=%s threshold=%.4f top_scores=%s",
            video_id,
            len(all_frames),
            len(searchable_frames),
            len(frames),
            ocr_frames,
            missing_image_frames,
            len(results),
            retrieval_method if results else "none",
            threshold,
            [frame["relevance_score"] for frame in scored_frames[:5]],
        )
        if not results:
            reason = (
                "no_semantic_or_lexical_match"
                if frames
                else "no_valid_embeddings_and_no_matchable_frame_text"
            )
            logger.info(
                "RAG frame retrieval returned zero results video_id=%s reason=%s",
                video_id,
                reason,
            )
        return results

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
            top_k=3,
            db=db,
            threshold=0.35,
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
            video_id=video_id,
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
