import json
import hashlib
import logging
import math
import threading
from collections import OrderedDict
from typing import List, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = settings.LOCAL_EMBEDDING_MODEL
EMBEDDING_VERSION = settings.LOCAL_EMBEDDING_VERSION
EMBEDDING_DIMENSION = 384
_CACHE_LIMIT = 1024


class LocalEmbeddingService:
    def __init__(self):
        self._model = None
        self._model_lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self._cache = OrderedDict()

    def _get_model(self):
        if self._model is not None:
            return self._model
        with self._model_lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(
                    EMBEDDING_MODEL,
                    device="cpu",
                    local_files_only=True,
                )
                dimension = self._model.get_sentence_embedding_dimension()
                if dimension != EMBEDDING_DIMENSION:
                    self._model = None
                    raise RuntimeError(
                        f"Embedding model {EMBEDDING_MODEL} produced an unexpected "
                        f"dimension: {dimension}."
                    )
                logger.info(
                    "Loaded local embedding model=%s version=%s dimensions=%s",
                    EMBEDDING_MODEL,
                    EMBEDDING_VERSION,
                    dimension,
                )
        return self._model

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        unique_texts = list(dict.fromkeys(str(text or "") for text in texts))
        embeddings_by_text = {}
        with self._cache_lock:
            for text in unique_texts:
                cached = self._cache.get(text)
                if cached is not None:
                    self._cache.move_to_end(text)
                    embeddings_by_text[text] = list(cached)

        missing = [text for text in unique_texts if text not in embeddings_by_text]
        if missing:
            model = self._get_model()
            vectors = model.encode(
                missing,
                batch_size=max(1, int(settings.EMBEDDING_BATCH_SIZE)),
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            for text, vector in zip(missing, vectors):
                values = [float(value) for value in vector]
                if len(values) != EMBEDDING_DIMENSION or not all(
                    math.isfinite(value) for value in values
                ):
                    raise RuntimeError("The local embedding model returned an invalid vector.")
                norm = math.sqrt(sum(value * value for value in values))
                if norm == 0:
                    raise RuntimeError("The local embedding model returned a zero vector.")
                values = [value / norm for value in values]
                embeddings_by_text[text] = values
            if len(vectors) != len(missing):
                raise RuntimeError("The local embedding model returned an unexpected result count.")

            with self._cache_lock:
                for text in missing:
                    self._cache[text] = list(embeddings_by_text[text])
                    self._cache.move_to_end(text)
                while len(self._cache) > _CACHE_LIMIT:
                    self._cache.popitem(last=False)

        return [list(embeddings_by_text[text]) for text in texts]


def serialize_embedding(vector: List[float], text: Optional[str] = None) -> str:
    if len(vector) != EMBEDDING_DIMENSION:
        raise ValueError(f"Expected {EMBEDDING_DIMENSION}-dimension embedding.")
    return json.dumps(
        {
            "model": EMBEDDING_MODEL,
            "version": EMBEDDING_VERSION,
            "dimensions": EMBEDDING_DIMENSION,
            "content_hash": (
                hashlib.sha256(text.encode("utf-8")).hexdigest()
                if text is not None
                else None
            ),
            "vector": vector,
        },
        separators=(",", ":"),
    )


def deserialize_embedding(
    value: Optional[str],
    text: Optional[str] = None,
) -> Optional[List[float]]:
    if not value:
        return None
    try:
        payload = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if (
        payload.get("model") != EMBEDDING_MODEL
        or payload.get("version") != EMBEDDING_VERSION
        or payload.get("dimensions") != EMBEDDING_DIMENSION
    ):
        return None
    if text is not None and payload.get("content_hash") != hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest():
        return None
    vector = payload.get("vector")
    if (
        not isinstance(vector, list)
        or len(vector) != EMBEDDING_DIMENSION
        or not all(
            isinstance(value, (int, float)) and math.isfinite(value)
            for value in vector
        )
    ):
        return None
    return [float(value) for value in vector]


embedding_service = LocalEmbeddingService()
