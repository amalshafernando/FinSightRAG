# app/pipeline/embedder.py
import logging
from typing import Iterable, List, Sequence, Optional, Any

import numpy as np
from sentence_transformers import SentenceTransformer
from supabase import create_client

from app.config import settings

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Lazy init of the embedding model and Supabase client so module import is cheap
def _load_model() -> SentenceTransformer:
    model_name = settings.EMBED_MODEL_NAME
    device = settings.EMBED_DEVICE
    logger.info("Loading embedding model %s on device %s", model_name, device)
    return SentenceTransformer(model_name, device=device, trust_remote_code=True)


def _create_supabase_client() -> Any:
    url = settings.SUPABASE_URL
    key = settings.SUPABASE_KEY_RESOLVED
    if not url or not key:
        raise RuntimeError("Supabase URL or key is not set in settings")
    return create_client(url, key)


_model: Optional[SentenceTransformer] = None
_supabase: Optional[Any] = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = _load_model()
    return _model


def _get_supabase() -> Any:
    global _supabase
    if _supabase is None:
        _supabase = _create_supabase_client()
    return _supabase


def generate_embeddings(texts: Sequence[str], batch_size: int = 64) -> List[List[float]]:
    """
    Generate embeddings for a sequence of texts. Returns a list of float lists.
    """
    model = _get_model()
    embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        arr = model.encode(batch, show_progress_bar=False)
        # Ensure we return plain Python lists (JSON serializable)
        if isinstance(arr, np.ndarray):
            arr = arr.tolist()
        else:
            arr = [e.tolist() if hasattr(e, "tolist") else list(e) for e in arr]
        embeddings.extend(arr)
    return embeddings


def insert_chunk_with_embedding(
    raw_doc_id: int,
    content: str,
    embedding: Sequence[float],
    metadata: dict,
    table_name: str = "document_chunks",
):
    """
    Insert a single chunk and its embedding into Supabase.
    Returns the Supabase response object.
    """
    supabase = _get_supabase()
    embedding_list = embedding.tolist() if hasattr(embedding, "tolist") else list(embedding)

    payload = {
        "raw_document_id": raw_doc_id,
        "content": content,
        "embedding": embedding_list,
        "metadata": metadata,
    }

    try:
        resp = supabase.table(table_name).insert(payload).execute()
        logger.debug("Inserted chunk (doc=%s) status=%s", raw_doc_id, getattr(resp, "status_code", None))
        return resp
    except Exception as exc:
        logger.exception("Failed to insert chunk into %s: %s", table_name, exc)
        raise


def process_and_store_chunks(raw_doc_id: int, chunks: Sequence[str], metadata: dict):
    """
    Generate embeddings for the provided chunks and store them in Supabase.
    Returns a list of insertion responses.
    """
    if not chunks:
        return []

    embeddings = generate_embeddings(chunks)
    responses = []
    for chunk, emb in zip(chunks, embeddings):
        responses.append(
            insert_chunk_with_embedding(raw_doc_id=raw_doc_id, content=chunk, embedding=emb, metadata=metadata)
        )
    return responses