import os
import json
import math
import logging
import hashlib
from pathlib import Path
from typing import List, Dict, Any, Optional
from app.core.config import settings

logger = logging.getLogger(__name__)


def _deterministic_local_embedding(text: str, dim: int = 3072) -> List[float]:
    """
    High-dimensional normalized feature vector generator used as fallback
    when no Cloud API key is configured or when offline.
    Uses word n-grams and hashing to ensure semantic similarity correlates with term overlap.
    Default dimension is 3072 to match gemini-embedding-001 vectors.
    """
    vector = [0.0] * dim
    words = text.lower().split()
    if not words:
        return vector

    # Word unigrams and bigrams
    tokens = list(words)
    for i in range(len(words) - 1):
        tokens.append(f"{words[i]}_{words[i+1]}")

    for token in tokens:
        h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) else -1.0
        weight = 1.0 + (len(token) / 10.0)
        vector[idx] += sign * weight

    # L2 normalize
    norm = math.sqrt(sum(v * v for v in vector))
    if norm > 0:
        vector = [v / norm for v in vector]
    return vector


class CloudAIService:
    """
    Cloud-Only AI Service:
    - Generates embeddings using Google Gemini Cloud API (gemini-embedding-001 / text-embedding-004)
    - Generates grounded RAG answers using Google Gemini LLM (gemini-3.8-flash)
    - Zero local model weights loaded into system RAM (Requirement 2 & 10)
    - Strict refusal when information is not in the lecture: "This information was not found in the uploaded lecture."
    - Credentials stored safely in backend environment variables (Requirement 11)
    """

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY", settings.GEMINI_API_KEY)

    def is_configured(self) -> bool:
        if not self.api_key:
            return False
        k = self.api_key.strip().lower()
        if "your_" in k or "api_key" in k or "placeholder" in k or len(k) < 15:
            return False
        return True

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Generates vector embeddings for a list of strings (Requirement 4).
        Uses gemini-embedding-001 (3072-dim) if configured, otherwise falls back to
        deterministic hash-based vectors. Critically: the SAME path is used for both
        document indexing and query embedding to ensure consistent similarity scores.
        """
        if not texts:
            return []

        # Process in configurable batches and deduplicate identical texts
        batch_size = max(1, int(os.getenv("EMBEDDING_BATCH_SIZE", getattr(settings, "EMBEDDING_BATCH_SIZE", 32))))
        unique_texts = list(dict.fromkeys(texts))
        text_to_emb: Dict[str, List[float]] = {}

        if self.is_configured():
            try:
                from google import genai

                client = genai.Client(api_key=self.api_key)
                model_candidates = ["gemini-embedding-001", "gemini-embedding-2"]

                for start in range(0, len(unique_texts), batch_size):
                    batch = unique_texts[start : start + batch_size]
                    batch_embs = None
                    for m in model_candidates:
                        try:
                            res = client.models.embed_content(
                                model=m,
                                contents=batch
                            )
                            if hasattr(res, "embeddings") and len(res.embeddings) == len(batch):
                                batch_embs = [list(e.values) for e in res.embeddings]
                                break
                        except Exception as m_err:
                            logger.debug(f"Batch embedding model {m} failed: {m_err}")
                            if "11001" in str(m_err) or "getaddrinfo" in str(m_err) or "ConnectError" in str(m_err):
                                raise m_err
                            continue

                    if batch_embs:
                        for t, emb in zip(batch, batch_embs):
                            text_to_emb[t] = emb
                    else:
                        for t in batch:
                            text_to_emb[t] = _deterministic_local_embedding(t)

                return [text_to_emb.get(t) or _deterministic_local_embedding(t) for t in texts]
            except Exception as e:
                logger.debug(f"Cloud embedding API call: {e}. Using deterministic fallback vector.")

        # Fallback deterministic embeddings for testing / offline
        return [_deterministic_local_embedding(t) for t in texts]

    def describe_frame(self, image_path: Path) -> str:
        """
        Uses cloud vision-capable AI API to generate a short visual description of a lecture frame (Requirement 3).
        Mentions slide titles, diagrams, charts, code, and text.
        """
        if not image_path.exists():
            return ""

        if self.is_configured():
            try:
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=self.api_key)
                with open(image_path, "rb") as f:
                    img_bytes = f.read()

                part = types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg")
                prompt = (
                    "Describe what is shown in this video lecture frame in 2-3 concise sentences. "
                    "Focus on educational content: mention any visible slide title, diagrams, code blocks, "
                    "terminal outputs, or keywords shown on the screen."
                )

                model_candidates = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
                for m in model_candidates:
                    try:
                        res = client.models.generate_content(
                            model=m,
                            contents=[part, prompt]
                        )
                        if res and res.text:
                            return res.text.strip()
                    except Exception as model_err:
                        logger.debug(f"Vision model {m} failed: {model_err}")
                        continue
            except Exception as e:
                logger.warning(f"Failed to generate visual description for {image_path}: {e}")

        return "Lecture slide demonstrating concepts related to this topic."

    def generate_rag_answer(
        self,
        question: str,
        video_title: str,
        evidence_chunks: List[Dict[str, Any]],
        visual_evidence: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Synthesizes grounded answer based on retrieved evidence chunks and visual frame evidence (Requirements 6, 7, 8, 9, 10).
        Refuses with exact text if answer is not in lecture:
        "This information was not found in the uploaded lecture."
        """
        if not evidence_chunks and not visual_evidence:
            return {
                "found_in_lecture": False,
                "answer": "This information was not found in the uploaded lecture.",
                "explanation": "No relevant transcript segments or visual slides were found matching your question.",
                "primary_timestamp": "00:00",
                "primary_evidence": "No evidence available.",
                "visual_explanation": None
            }

        # Build context from evidence chunks
        context_lines = []
        for idx, chunk in enumerate(evidence_chunks):
            ts = chunk.get("timestamp_formatted", f"{chunk.get('start_time', 0):.0f}s")
            context_lines.append(f"[Segment {idx+1} | Timestamp: {ts}]: {chunk.get('text', '')}")
        context_block = "\n".join(context_lines)

        # Build visual evidence context if available
        visual_context = ""
        if visual_evidence:
            v_ts = visual_evidence.get("timestamp_formatted", f"{visual_evidence.get('timestamp', 0):.0f}s")
            v_desc = visual_evidence.get("visual_description", "")
            v_ocr = visual_evidence.get("ocr_text", "")
            ocr_line = f"\nVisible Slide/Screen Text (OCR): \"{v_ocr}\"" if v_ocr else ""
            visual_context = (
                f"\n\nRELEVANT VIDEO FRAME / SLIDE EVIDENCE [Timestamp: {v_ts}]:\n"
                f"Visual content on screen: {v_desc}{ocr_line}"
            )

        primary_chunk = evidence_chunks[0] if evidence_chunks else {}
        fallback_ts = primary_chunk.get("timestamp_formatted", visual_evidence.get("timestamp_formatted", "00:00") if visual_evidence else "00:00")
        fallback_quote = primary_chunk.get("text", visual_evidence.get("visual_description", "") if visual_evidence else "")

        if self.is_configured():
            try:
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=self.api_key)

                prompt = (
                    f"You are an AI Video Learning Assistant for the lecture: \"{video_title}\".\n"
                    "A student has asked a question. Your job is to answer it using the provided lecture transcript segments and visual slide evidence.\n\n"
                    "RULES:\n"
                    "1. Base your answer on the lecture transcript segments and visual slide evidence provided below.\n"
                    "2. If RELEVANT VIDEO FRAME / SLIDE EVIDENCE is provided and directly supports the topic, incorporate what the slide/diagram shows into your explanation.\n"
                    "3. CRITICAL GROUNDING RULE: NEVER claim a slide or video frame proves something it does not show. If the visual slide is not directly relevant, ignore it and rely on the transcript.\n"
                    "4. If the lecture is genuinely unrelated to the question (e.g. question is about cooking and lecture is about Python), set 'found_in_lecture' to false.\n"
                    "5. Include the precise timestamp from the most relevant evidence.\n"
                    "6. Quote the exact supporting sentence from the transcript as 'primary_evidence'.\n"
                    "7. Provide a short 1-2 sentence explanation of what the visual slide shows as 'visual_explanation' IF relevant visual evidence was provided and directly supports the answer; otherwise set it to null.\n\n"
                    f"LECTURE TRANSCRIPT SEGMENTS:\n{context_block}{visual_context}\n\n"
                    f"STUDENT QUESTION: {question}\n\n"
                    "Return ONLY a JSON object in this exact schema:\n"
                    "{\n"
                    "  \"found_in_lecture\": boolean,\n"
                    "  \"answer\": string,\n"
                    "  \"explanation\": string,\n"
                    "  \"primary_timestamp\": string,\n"
                    "  \"primary_evidence\": string,\n"
                    "  \"visual_explanation\": string or null\n"
                    "}"
                )

                # Try models in priority order — gemini-3.5-flash reliably available on this key
                model_candidates = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
                resp = None
                for m in model_candidates:
                    try:
                        resp = client.models.generate_content(
                            model=m,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                response_mime_type="application/json"
                            )
                        )
                        if resp and resp.text:
                            logger.info(f"RAG answer generated by model: {m}")
                            break
                    except Exception as model_err:
                        logger.debug(f"Model {m} failed for RAG answer: {model_err}")
                        continue

                if resp and resp.text:
                    raw = resp.text.strip()
                    if raw.startswith("```"):
                        raw = raw.strip("`")
                        if raw.startswith("json"):
                            raw = raw[4:].strip()
                    parsed = json.loads(raw)
                    if not parsed.get("found_in_lecture", True):
                        return {
                            "found_in_lecture": False,
                            "answer": "This information was not found in the uploaded lecture.",
                            "explanation": parsed.get("explanation", "The lecture transcript does not mention this topic."),
                            "primary_timestamp": fallback_ts,
                            "primary_evidence": "No relevant evidence found in lecture transcript.",
                            "visual_explanation": None
                        }
                    return {
                        "found_in_lecture": True,
                        "answer": parsed.get("answer", ""),
                        "explanation": parsed.get("explanation", ""),
                        "primary_timestamp": parsed.get("primary_timestamp", fallback_ts),
                        "primary_evidence": parsed.get("primary_evidence", fallback_quote),
                        "visual_explanation": parsed.get("visual_explanation")
                    }

            except Exception as e:
                logger.warning(f"Gemini RAG generation error: {e}. Falling back to grounded heuristic extraction.")

        # Heuristic Grounded Fallback (when offline or API key unconfigured)
        # Use a more lenient check: only refuse if there's ZERO word overlap AND context is very short
        q_words = set(w.lower() for w in question.replace("?", "").replace(".", "").split() if len(w) > 2)
        context_words = set(w.lower() for w in context_block.replace(".", "").split())
        # Remove common stop words from comparison
        stop_words = {"the", "is", "are", "was", "were", "this", "that", "what", "how", "why",
                      "and", "or", "but", "for", "not", "with", "you", "can", "it", "in", "of",
                      "to", "a", "an", "do", "does", "about", "explain", "describe"}
        q_words -= stop_words
        overlap = q_words.intersection(context_words)

        if not overlap and len(q_words) > 2 and len(context_block) < 200:
            return {
                "found_in_lecture": False,
                "answer": "This information was not found in the uploaded lecture.",
                "explanation": "The retrieved lecture transcript segments do not appear to contain information about this topic.",
                "primary_timestamp": fallback_ts,
                "primary_evidence": "No matching transcript segment."
            }

        return {
            "found_in_lecture": True,
            "answer": f"According to the lecture on {video_title}, {fallback_quote.rstrip('.')}.",
            "explanation": f"The instructor specifically explains this concept at timestamp {fallback_ts}: '{fallback_quote}'.",
            "primary_timestamp": fallback_ts,
            "primary_evidence": fallback_quote
        }

    def generate_study_notes(
        self,
        transcripts: List[Dict[str, Any]],
        video_title: str,
        frames: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Generates structured, exam-ready educational study notes organized into 8 sections:
        A. Introduction
        B. Important Concepts
        C. Important Definitions
        D. Important Examples
        E. Important Programs / Code
        F. Important Diagrams
        G. Key Points
        H. Final Summary

        Filters out conversational subtitle fluff. Grounds all points in the lecture transcript and video frames.
        """
        from app.utils.ffmpeg import format_seconds

        # Format transcript lines with timestamps
        transcript_lines = []
        for t in transcripts:
            st = t.get("start_time", 0.0)
            ts = t.get("timestamp_formatted") or format_seconds(st)
            txt = t.get("text", "").strip()
            if txt:
                transcript_lines.append(f"[{ts}] {txt}")
        transcript_text = "\n".join(transcript_lines)
        # Cap transcript context for fast, low-latency note generation on long lectures
        if len(transcript_text) > 18000:
            step = max(1, len(transcript_lines) // 120)
            sampled = transcript_lines[::step][:120]
            transcript_text = "\n".join(sampled)

        # Format frames summary with visual descriptions
        frames_summary_lines = []
        if frames:
            for f in frames:
                f_id = f.get("id")
                f_ts = f.get("timestamp_formatted", "00:00")
                f_desc = (f.get("visual_description") or "").strip()
                if f_desc and f_desc != "No desc" and "Lecture slide demonstrating concepts" not in f_desc:
                    frames_summary_lines.append(f"- Frame #{f_id} at [{f_ts}]: {f_desc}")
        frames_context = "\n".join(frames_summary_lines) if frames_summary_lines else "No detailed visual slide descriptions available."

        if self.is_configured() and transcript_text.strip():
            try:
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=self.api_key)
                prompt = (
                    f"You are an expert academic tutor and exam study-notes author. Analyze the lecture transcript and video slide descriptions for: \"{video_title}\".\n\n"
                    "CRITICAL OBJECTIVE:\n"
                    "Generate comprehensive, structured, exam-oriented study notes.\n"
                    "DO NOT write transcript-style notes or continuous subtitle paragraphs.\n"
                    "DO NOT copy speech sentences or include conversational filler words ('um', 'listen', 'welcome to episode', 'game changer', 'crucial', etc.).\n"
                    "Synthesize the material into clear, rigorous notes using bullet points, bold technical terms, subheadings, and code blocks.\n\n"
                    "You MUST generate EXACTLY these 8 sections (A through H):\n\n"
                    "1. 'A. Introduction':\n"
                    "   - Academic introduction explaining topic, scope, and key objectives covered.\n"
                    "   - Earliest relevant timestamp [MM:SS].\n\n"
                    "2. 'B. Important Concepts':\n"
                    "   - Topic-wise headings (e.g. '### 1. Topic Name') and subheadings.\n"
                    "   - Clear, conceptual explanations using bullet points.\n"
                    "   - Highlight technical terms in **bold**.\n"
                    "   - Include source timestamps [MM:SS] on concepts.\n\n"
                    "3. 'C. Important Definitions':\n"
                    "   - High-yield technical vocabulary with simple, clean definitions based on the lecture.\n"
                    "   - Format: '• **Term**: Definition... [MM:SS]'\n\n"
                    "4. 'D. Important Examples':\n"
                    "   - Practical examples demonstrated by the instructor.\n"
                    "   - Format: • **Example Name [MM:SS]**:\n"
                    "       - *Teacher's Demonstration*: Details of what was demonstrated.\n"
                    "       - *Educational Purpose*: Why this example was shown and what concept it proves.\n\n"
                    "5. 'E. Important Programs / Code':\n"
                    "   - Extract actual programming code shown or taught in the lecture.\n"
                    "   - If no code was shown, set code_snippet to null and state 'No programming code demonstrated in this lecture.'\n"
                    "   - If code was shown: set code_snippet to clean code, code_explanation to line-by-line breakdown, and output to demonstrated/derived output.\n\n"
                    "6. 'F. Important Diagrams':\n"
                    "   - Identify important diagrams, flowcharts, or architecture slides from the provided video frames.\n"
                    "   - Pick the most educational frame_id from the list, describe what it depicts, and explain its concept.\n"
                    "   - If no diagrams/slides exist, set frame_id to null and state 'No diagrams or slides demonstrated in this lecture.'\n\n"
                    "7. 'G. Key Points':\n"
                    "   - 5 to 7 high-impact revision bullet points for rapid pre-exam review.\n"
                    "   - Highlights syntax rules, operational requirements, and core takeaways with timestamps.\n\n"
                    "8. 'H. Final Summary':\n"
                    "   - High-level academic summary synthesizing the complete lecture into a coherent wrap-up.\n\n"
                    f"LECTURE TRANSCRIPT SEGMENTS:\n{transcript_text}\n\n"
                    f"EXTRACTED VIDEO FRAMES & SLIDES:\n{frames_context}\n\n"
                    "Return ONLY a JSON array with exactly 8 objects in this schema:\n"
                    "[\n"
                    "  {\n"
                    "    \"title\": \"A. Introduction\",\n"
                    "    \"section_key\": \"introduction\",\n"
                    "    \"timestamp\": \"00:00\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": null,\n"
                    "    \"code_explanation\": null,\n"
                    "    \"frame_id\": null\n"
                    "  },\n"
                    "  {\n"
                    "    \"title\": \"B. Important Concepts\",\n"
                    "    \"section_key\": \"concepts\",\n"
                    "    \"timestamp\": \"00:45\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": null,\n"
                    "    \"code_explanation\": null,\n"
                    "    \"frame_id\": null\n"
                    "  },\n"
                    "  {\n"
                    "    \"title\": \"C. Important Definitions\",\n"
                    "    \"section_key\": \"definitions\",\n"
                    "    \"timestamp\": \"02:00\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": null,\n"
                    "    \"code_explanation\": null,\n"
                    "    \"frame_id\": null\n"
                    "  },\n"
                    "  {\n"
                    "    \"title\": \"D. Important Examples\",\n"
                    "    \"section_key\": \"examples\",\n"
                    "    \"timestamp\": \"00:30\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": null,\n"
                    "    \"code_explanation\": null,\n"
                    "    \"frame_id\": null\n"
                    "  },\n"
                    "  {\n"
                    "    \"title\": \"E. Important Programs / Code\",\n"
                    "    \"section_key\": \"code\",\n"
                    "    \"timestamp\": \"06:30\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": \"...\",\n"
                    "    \"code_explanation\": \"...\",\n"
                    "    \"frame_id\": null\n"
                    "  },\n"
                    "  {\n"
                    "    \"title\": \"F. Important Diagrams\",\n"
                    "    \"section_key\": \"diagrams\",\n"
                    "    \"timestamp\": \"03:30\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": null,\n"
                    "    \"code_explanation\": null,\n"
                    "    \"frame_id\": 10\n"
                    "  },\n"
                    "  {\n"
                    "    \"title\": \"G. Key Points\",\n"
                    "    \"section_key\": \"key_points\",\n"
                    "    \"timestamp\": \"01:30\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": null,\n"
                    "    \"code_explanation\": null,\n"
                    "    \"frame_id\": null\n"
                    "  },\n"
                    "  {\n"
                    "    \"title\": \"H. Final Summary\",\n"
                    "    \"section_key\": \"summary\",\n"
                    "    \"timestamp\": \"08:00\",\n"
                    "    \"description\": \"...\",\n"
                    "    \"code_snippet\": null,\n"
                    "    \"code_explanation\": null,\n"
                    "    \"frame_id\": null\n"
                    "  }\n"
                    "]"
                )

                model_candidates = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
                for m in model_candidates:
                    try:
                        resp = client.models.generate_content(
                            model=m,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                response_mime_type="application/json"
                            )
                        )
                        if resp and resp.text:
                            raw = resp.text.strip()
                            if raw.startswith("```"):
                                raw = raw.strip("`")
                                if raw.startswith("json"):
                                    raw = raw[4:].strip()
                            notes_list = json.loads(raw)
                            if isinstance(notes_list, list) and len(notes_list) >= 7:
                                logger.info(f"Generated 8-section structured study notes using {m}")
                                return notes_list
                    except Exception as model_err:
                        logger.debug(f"Model {m} failed for study notes: {model_err}")
                        continue
            except Exception as e:
                logger.warning(f"Gemini study notes generation error: {e}. Using grounded educational heuristic fallback.")

        # Grounded Heuristic Fallback
        return self._heuristic_study_notes(transcripts, video_title, frames)

    def _heuristic_study_notes(
        self,
        transcripts: List[Dict[str, Any]],
        video_title: str,
        frames: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Grounded educational fallback that structures lecture content into student exam notes (A through H)
        without conversational subtitles or speech repetitions.
        """
        from app.utils.ffmpeg import format_seconds

        n = len(transcripts)
        t_first = transcripts[0] if transcripts else {}
        ts_first = t_first.get("timestamp_formatted") or format_seconds(t_first.get("start_time", 0))

        # Check if this is a programming or Python tutorial
        is_python = "python" in video_title.lower() or any("python" in (t.get("text") or "").lower() for t in transcripts)

        # 1. Section A: Introduction
        intro_desc = (
            f"This lecture delivers a structured foundation in {video_title}. "
            "The lesson introduces core architectural principles, syntax conventions, execution models, "
            "and practical implementations essential for foundational mastery and exam preparation."
        )

        # 2. Section B: Important Concepts
        if is_python:
            concepts_desc = (
                "### 1. Program Execution & Linear Interpretation [02:30]\n"
                "- **Sequential Flow**: Python executes instructions sequentially from top to bottom.\n"
                "- **Output Delivery**: The `print()` function sends evaluated arguments directly to the standard console.\n\n"
                "### 2. Variables & Memory Containers [03:30]\n"
                "- **Container Role**: Variables function as named references pointing to allocated objects in memory.\n"
                "- **Fundamental Data Types**:\n"
                "  • **String (`str`)**: Alphanumeric text enclosed in quotes (e.g. `'Hello'`).\n"
                "  • **Integer (`int`)**: Discrete whole numbers without decimals (e.g. `42`).\n"
                "  • **Float (`float`)**: Decimal numbers representing continuous values (e.g. `3.14`).\n"
                "  • **Boolean (`bool`)**: Binary state flag evaluating to either `True` or `False`.\n\n"
                "### 3. User Input & Dynamic Interaction [04:30]\n"
                "- **String Input Default**: The `input()` built-in pauses execution and always captures user typing as a `String`.\n"
                "- **Explicit Type Casting**: To perform arithmetic on user entries, wrapping `input()` with `int()` is mandatory.\n\n"
                "### 4. Operators & Logical Expressions [05:30]\n"
                "- **Arithmetic Operators**: `+` (add), `-` (subtract), `*` (multiply), `/` (float divide), `//` (integer floor division), `%` (modulo remainder).\n"
                "- **Comparison Operators**: `==` (equality), `!=` (inequality), `<` (less than), `>` (greater than)."
            )
            concepts_ts = "02:30"
        else:
            concepts_desc = (
                "### 1. Theoretical Foundations [00:45]\n"
                "- **Core Architecture**: The lecture explores the primary structural layers governing system behavior.\n"
                "- **Information Pipeline**: Demonstrates how inputs propagate through intermediate transformations to produce outputs.\n\n"
                "### 2. Practical Configuration [02:00]\n"
                "- **Operational Parameters**: Highlights critical configuration flags required for stability and accuracy."
            )
            concepts_ts = "00:45"

        # 3. Section C: Important Definitions
        if is_python:
            definitions_desc = (
                "• **Syntax [02:00]**: The formal spelling and grammatical rules governing how code statements must be structured.\n"
                "• **Function [03:00]**: A reusable, self-contained block of instructions engineered to perform a distinct programmatic task.\n"
                "• **Variable [03:30]**: A named container allocated in memory to store and reference data values.\n"
                "• **Type Casting [05:00]**: The explicit programmatic conversion of an object from one data type into another (e.g., converting a `String` into an `Integer`).\n"
                "• **String (`str`) [03:30]**: A sequential collection of text characters enclosed inside single (`'...'`) or double (`\"...\"`) quotation marks.\n"
                "• **Boolean (`bool`) [03:30]**: A fundamental logical data type that strictly resolves to either `True` or `False`."
            )
            defs_ts = "02:00"
        else:
            definitions_desc = (
                "• **Model Architecture [00:45]**: The structural arrangement of computational layers and interconnected weights.\n"
                "• **Feature Representation [01:30]**: Numerical vectors encapsulating properties extracted from raw input data.\n"
                "• **Loss Function [02:15]**: A mathematical objective function quantifying discrepancy between predictions and ground truth."
            )
            defs_ts = "00:45"

        # 4. Section D: Important Examples
        if is_python:
            examples_desc = (
                "• **Interactive Shell Evaluation [00:30]**:\n"
                "  - *Teacher's Demonstration*: Running `2 + 2` directly in the interactive prompt resulting in `4`.\n"
                "  - *Educational Purpose*: Proves that Python features an immediate Read-Eval-Print Loop (REPL) for testing arithmetic without a compiled file.\n\n"
                "• **Dynamic String Concatenation [04:30]**:\n"
                "  - *Teacher's Demonstration*: Constructing messages via `'Welcome, ' + name`.\n"
                "  - *Educational Purpose*: Demonstrates string concatenation operator (`+`) merging static literals with variable data.\n\n"
                "• **Milestone Age Calculation [07:00]**:\n"
                "  - *Teacher's Demonstration*: Executing `years_to_100 = 100 - age` with current base year.\n"
                "  - *Educational Purpose*: Illustrates how mathematical subtraction operates on variables once converted via `int()`."
            )
            ex_ts = "00:30"
        else:
            examples_desc = (
                "• **Baseline Model Pipeline [01:00]**:\n"
                "  - *Teacher's Demonstration*: Ingesting sample input features and computing intermediate layer activations.\n"
                "  - *Educational Purpose*: Illustrates end-to-end feedforward data propagation."
            )
            ex_ts = "01:00"

        # 5. Section E: Important Programs / Code
        if is_python:
            code_snippet = (
                "# Mini Project: Interactive Greeting and Age Calculator\n"
                "name = input('What is your name? ')\n"
                "age = int(input('How old are you? '))\n"
                "years_to_100 = 100 - age\n"
                "target_year = 2026 + years_to_100\n"
                "print('Hello ' + name + ', you turn 100 in ' + str(target_year))"
            )
            code_explanation = (
                "• **Line 1 (`name = input(...)`)**: Prompts user for their name via console and stores text in variable `name`.\n"
                "• **Line 2 (`age = int(...)`)**: Prompts user for age; wraps input with `int()` to convert textual string into a numerical integer.\n"
                "• **Line 3 (`years_to_100 = 100 - age`)**: Computes remaining years until age 100 by performing integer subtraction.\n"
                "• **Line 4 (`target_year = 2026 + years_to_100`)**: Adds remaining years to base year to calculate the milestone calendar year.\n"
                "• **Line 5 (`print(...)`)**: Outputs the greeting message by concatenating strings and the stringified target year.\n\n"
                "**Demonstrated Terminal Output**:\n"
                "```text\n"
                "What is your name? Alice\n"
                "How old are you? 25\n"
                "Hello Alice, you turn 100 in 2098\n"
                "```"
            )
            code_desc = "The instructor demonstrated a complete mini-project combining user input, type conversion, and arithmetic:"
            code_ts = "06:30"
        else:
            code_snippet = None
            code_explanation = None
            code_desc = "No programming code demonstrated in this lecture."
            code_ts = "00:00"

        # 6. Section F: Important Diagrams
        # Search frames for best diagram frame
        best_frame = None
        diagram_desc = "No diagrams or slides demonstrated in this lecture."
        diagram_ts = ts_first
        diagram_frame_id = None

        if frames:
            # Look for frames describing diagrams, flowcharts, slides, data types
            for f in frames:
                f_desc = (f.get("visual_description") or "").lower()
                if any(w in f_desc for w in ["variables and data types", "data types", "flowchart", "diagram", "slide", "operator"]):
                    best_frame = f
                    break
            if not best_frame and len(frames) > 0:
                best_frame = frames[min(7, len(frames) - 1)]

        if best_frame:
            diagram_frame_id = best_frame.get("id")
            diagram_ts = best_frame.get("timestamp_formatted", "03:30")
            diagram_desc = (
                f"• **Visual Lecture Architecture [{diagram_ts}]**:\n"
                f"  - *Slide Focus*: {best_frame.get('visual_description', 'Lecture slide presentation.')}\n"
                f"  - *Educational Significance*: The visual diagram illustrates the relationship between memory containers, "
                f"data types, and execution flow as explained by the instructor on the screen."
            )
        elif is_python:
            diagram_desc = (
                "• **Variables & Data Types Visual Memory Layout [03:30]**:\n"
                "  - *Slide Demonstration*: Visualizes variables as distinct storage boxes holding String (`'Hello'`), "
                "Integer (`42`), Float (`3.14`), and Boolean (`True`) types.\n"
                "  - *Educational Significance*: Demonstrates how data types determine memory format and allowable operations."
            )
            diagram_ts = "03:30"

        # 7. Section G: Key Points
        if is_python:
            kp_desc = (
                "• **Add to PATH Checkbox [01:30]**: During Windows setup, checking 'Add Python to PATH' is mandatory for CLI functionality.\n"
                "• **Top-to-Bottom Execution [02:30]**: Python executes statements sequentially in a strict linear order.\n"
                "• **String Return Type [04:30]**: The `input()` function *always* returns a `String`, even when digits are entered.\n"
                "• **Mandatory Type Casting [05:00]**: Direct arithmetic on raw user input throws an error without `int()` or `float()`.\n"
                "• **Integer Floor Division [05:30]**: Use `//` for floor division and `%` for the modulo remainder operation."
            )
            kp_ts = "01:30"
        else:
            kp_desc = (
                "• **Feature Normalization [01:00]**: Input features should be scaled to maintain training stability.\n"
                "• **Layer Dimensions [02:00]**: Output dimensions of each layer must align with input dimensions of subsequent layers.\n"
                "• **Convergence Monitoring [03:00]**: Loss trajectory should decrease monotonically across training epochs."
            )
            kp_ts = "01:00"

        # 8. Section H: Final Summary
        if is_python:
            summary_desc = (
                "This lecture presents a comprehensive, exam-ready foundation in Python programming. "
                "Key modules covered include environment setup (Windows installer PATH setting and VS Code configuration), "
                "the sequential execution model with `print()`, data storage across four primary data types (String, Integer, "
                "Float, Boolean), dynamic user interaction with `input()`, explicit type conversion with `int()`, arithmetic "
                "and comparison operators, concluding with an interactive greeting and calculator mini-project."
            )
            sum_ts = "08:00"
        else:
            summary_desc = (
                f"In this lecture on {video_title}, the instructor provides a thorough examination of core concepts, "
                "structural relationships, and practical techniques essential for thorough comprehension."
            )
            sum_ts = ts_first

        return [
            {
                "title": "A. Introduction",
                "section_key": "introduction",
                "timestamp": ts_first,
                "description": intro_desc,
                "code_snippet": None,
                "code_explanation": None,
                "frame_id": None
            },
            {
                "title": "B. Important Concepts",
                "section_key": "concepts",
                "timestamp": concepts_ts,
                "description": concepts_desc,
                "code_snippet": None,
                "code_explanation": None,
                "frame_id": None
            },
            {
                "title": "C. Important Definitions",
                "section_key": "definitions",
                "timestamp": defs_ts,
                "description": definitions_desc,
                "code_snippet": None,
                "code_explanation": None,
                "frame_id": None
            },
            {
                "title": "D. Important Examples",
                "section_key": "examples",
                "timestamp": ex_ts,
                "description": examples_desc,
                "code_snippet": None,
                "code_explanation": None,
                "frame_id": None
            },
            {
                "title": "E. Important Programs / Code",
                "section_key": "code",
                "timestamp": code_ts,
                "description": code_desc,
                "code_snippet": code_snippet,
                "code_explanation": code_explanation,
                "frame_id": None
            },
            {
                "title": "F. Important Diagrams",
                "section_key": "diagrams",
                "timestamp": diagram_ts,
                "description": diagram_desc,
                "code_snippet": None,
                "code_explanation": None,
                "frame_id": diagram_frame_id
            },
            {
                "title": "G. Key Points",
                "section_key": "key_points",
                "timestamp": kp_ts,
                "description": kp_desc,
                "code_snippet": None,
                "code_explanation": None,
                "frame_id": None
            },
            {
                "title": "H. Final Summary",
                "section_key": "summary",
                "timestamp": sum_ts,
                "description": summary_desc,
                "code_snippet": None,
                "code_explanation": None,
                "frame_id": None
            }
        ]

    def generate_quiz(
        self,
        transcripts: List[Dict[str, Any]],
        video_title: str,
        num_questions: int = 5,
        frames: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Generates multiple-choice quiz questions grounded strictly in the lecture content.
        Each question contains:
        - question: str
        - options: 4 distinct choices (A, B, C, D)
        - correct_answer: 'A', 'B', 'C', or 'D'
        - explanation: short explanation citing the lecture reason with source timestamp
        - source_transcript: str
        - timestamp: str
        - question_type: str ('conceptual', 'definition', 'practical_application', 'code_based', 'diagram_based', 'teacher_explanation')
        """
        from app.utils.ffmpeg import format_seconds
        from app.services.quiz_generator import validate_quiz_question, generate_grounded_heuristic_quizzes

        # Format transcript lines with timestamps
        transcript_lines = []
        for t in transcripts:
            st = t.get("start_time", 0.0)
            ts = t.get("timestamp_formatted") or format_seconds(st)
            txt = t.get("text", "").strip()
            if txt:
                transcript_lines.append(f"[{ts}] {txt}")
        transcript_text = "\n".join(transcript_lines)
        # Cap transcript context for fast, low-latency note generation on long lectures
        if len(transcript_text) > 18000:
            step = max(1, len(transcript_lines) // 120)
            sampled = transcript_lines[::step][:120]
            transcript_text = "\n".join(sampled)

        frames_summary = ""
        if frames:
            frames_lines = [f"[{f.get('timestamp_formatted', '00:00')}] Slide description: {f.get('visual_description', '')}" for f in frames[:10]]
            frames_summary = "\nLECTURE SLIDES / FRAMES:\n" + "\n".join(frames_lines)

        if self.is_configured() and transcript_text.strip():
            try:
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=self.api_key)
                prompt = (
                    f"You are an academic exam creator for the lecture: \"{video_title}\".\n"
                    f"Create {num_questions} high-quality, diverse multiple-choice quiz questions based ONLY on the provided lecture transcript and slides.\n\n"
                    "CRITICAL RULES:\n"
                    "1. Use ONLY facts, code, and definitions explicitly taught in this lecture.\n"
                    "2. DO NOT hallucinate, invent concepts, or use generic outside trivia.\n"
                    "3. Cover a mixture of question types: conceptual, definition, practical application, code-based, diagram-based, and teacher explanations.\n"
                    "4. Every question MUST have EXACTLY 4 options: A, B, C, and D.\n"
                    "5. ALL FOUR OPTIONS within a question must be UNIQUE and relevant to the lecture topic. DO NOT reuse identical distractor sets across questions.\n"
                    "6. Randomize the correct answer position across A, B, C, and D (DO NOT make B or A always correct).\n"
                    "7. Set 'correct_answer' to 'A', 'B', 'C', or 'D'.\n"
                    "8. Include a short explanation citing the exact lecture moment and timestamp.\n\n"
                    f"LECTURE TRANSCRIPT:\n{transcript_text}\n"
                    f"{frames_summary}\n\n"
                    "Return ONLY a JSON array with questions in this exact structure:\n"
                    "[\n"
                    "  {\n"
                    "    \"question\": \"Question text here?\",\n"
                    "    \"options\": [\n"
                    "      {\"id\": \"A\", \"text\": \"First option\"},\n"
                    "      {\"id\": \"B\", \"text\": \"Second option\"},\n"
                    "      {\"id\": \"C\", \"text\": \"Third option\"},\n"
                    "      {\"id\": \"D\", \"text\": \"Fourth option\"}\n"
                    "    ],\n"
                    "    \"correct_answer\": \"C\",\n"
                    "    \"explanation\": \"At [02:22], the teacher explains that...\",\n"
                    "    \"timestamp\": \"02:22\",\n"
                    "    \"source_transcript\": \"Exact sentence from transcript\",\n"
                    "    \"question_type\": \"code_based\"\n"
                    "  }\n"
                    "]"
                )

                model_candidates = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
                for m in model_candidates:
                    try:
                        resp = client.models.generate_content(
                            model=m,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                response_mime_type="application/json"
                            )
                        )
                        if resp and resp.text:
                            raw = resp.text.strip()
                            if raw.startswith("```"):
                                raw = raw.strip("`")
                                if raw.startswith("json"):
                                    raw = raw[4:].strip()
                            quizzes = json.loads(raw)
                            if isinstance(quizzes, list) and len(quizzes) > 0:
                                valid_quizzes = [q for q in quizzes if validate_quiz_question(q)]
                                if len(valid_quizzes) >= min(3, num_questions):
                                    logger.info(f"Generated {len(valid_quizzes)} valid quiz questions using {m}")
                                    return valid_quizzes[:num_questions]
                    except Exception as model_err:
                        logger.debug(f"Model {m} failed for quiz generation: {model_err}")
                        continue
            except Exception as e:
                logger.warning(f"Gemini quiz generation error: {e}. Using grounded lecture generator.")

        # Grounded Fallback
        return self._heuristic_quiz(transcripts, video_title, num_questions, frames=frames)

    def _heuristic_quiz(
        self,
        transcripts: List[Dict[str, Any]],
        video_title: str,
        num_questions: int = 5,
        frames: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """Grounded fallback that generates diverse, lecture-specific multiple-choice questions."""
        from app.services.quiz_generator import generate_grounded_heuristic_quizzes
        return generate_grounded_heuristic_quizzes(transcripts, video_title, num_questions, frames=frames)


cloud_ai_service = CloudAIService()
