import unicodedata
from pathlib import Path
from time import perf_counter

import chromadb
from sentence_transformers import SentenceTransformer

CHROMA_DIR = Path("chroma_db")
COLLECTION_NAME = "sourcemate_chunks"
EMBEDDING_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

_embedding_model: SentenceTransformer | None = None
_chroma_client = None
_collection = None


def get_embedding_model() -> SentenceTransformer:
    """Load and cache the multilingual Sentence Transformer embedding model."""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _embedding_model


def get_chroma_client():
    """Return the persistent ChromaDB client."""
    global _chroma_client
    if _chroma_client is None:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return _chroma_client


def get_chroma_collection():
    """Return the persistent ChromaDB collection for document chunks."""
    global _collection
    if _collection is None:
        _collection = get_chroma_client().get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"embedding_model": EMBEDDING_MODEL_NAME},
        )
    return _collection


def needs_reindex() -> bool:
    """Return True if the existing ChromaDB collection used a different embedding model."""
    collection = get_chroma_collection()
    return (collection.metadata or {}).get("embedding_model") != EMBEDDING_MODEL_NAME


def reset_chroma_collection():
    """Recreate the ChromaDB collection cleanly for the current embedding model."""
    global _collection
    client = get_chroma_client()
    try:
        client.delete_collection(name=COLLECTION_NAME)
    except Exception:
        pass
    _collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"embedding_model": EMBEDDING_MODEL_NAME},
    )
    return _collection


def warm_up_vector_store() -> None:
    """Preload the embedding model and ChromaDB collection once at startup."""
    get_embedding_model()
    get_chroma_collection()


def split_text_into_chunks(
    text: str, chunk_size: int = 500, chunk_overlap: int = 100
) -> list[str]:
    """Split a page's text into overlapping character chunks."""
    if chunk_size <= chunk_overlap:
        raise ValueError("chunk_size must be greater than chunk_overlap.")

    normalized = unicodedata.normalize("NFC", text)
    cleaned = " ".join(normalized.split())
    if not cleaned:
        return []

    chunks: list[str] = []
    start = 0
    step = chunk_size - chunk_overlap

    while start < len(cleaned):
        end = start + chunk_size
        chunks.append(cleaned[start:end])
        if end >= len(cleaned):
            break
        start += step

    return chunks


def store_document_chunks(document_id: int, pages_text: list[str]) -> list[str]:
    """Chunk each page, embed with Sentence Transformers, and save in ChromaDB."""
    chunk_ids: list[str] = []
    chunk_texts: list[str] = []
    metadatas: list[dict[str, int]] = []

    for page_number, page_text in enumerate(pages_text, start=1):
        page_chunks = split_text_into_chunks(page_text)
        for chunk_index, chunk in enumerate(page_chunks, start=1):
            chunk_ids.append(f"doc_{document_id}_p{page_number}_c{chunk_index}")
            chunk_texts.append(chunk)
            metadatas.append(
                {
                    "document_id": document_id,
                    "page_number": page_number,
                    "chunk_index": chunk_index,
                }
            )

    if not chunk_texts:
        return []

    model = get_embedding_model()
    embeddings = model.encode(chunk_texts).tolist()

    collection = get_chroma_collection()
    collection.add(
        ids=chunk_ids,
        documents=chunk_texts,
        embeddings=embeddings,
        metadatas=metadatas,
    )
    return chunk_ids


def delete_document_chunks(chunk_ids: list[str]) -> None:
    """Remove chunks from ChromaDB if a surrounding upload step fails."""
    if not chunk_ids:
        return
    get_chroma_collection().delete(ids=chunk_ids)


def delete_document_from_chroma(document_id: int) -> None:
    """Delete all stored chunks belonging to a specific document."""
    get_chroma_collection().delete(where={"document_id": document_id})


def search_document_chunks_timed(
    document_id: int, query: str | list[str], top_k: int = 3
) -> tuple[list[dict], float, float]:
    """Search ChromaDB using one or more queries and return (matches, embedding_ms, chroma_ms)."""
    raw_queries = [query] if isinstance(query, str) else list(query)
    normalized_queries = [
        unicodedata.normalize("NFC", q).strip() for q in raw_queries if q and q.strip()
    ]
    if not normalized_queries:
        return [], 0.0, 0.0

    model = get_embedding_model()
    t_embed_start = perf_counter()
    query_embeddings = model.encode(normalized_queries).tolist()
    embedding_ms = (perf_counter() - t_embed_start) * 1000

    collection = get_chroma_collection()
    t_chroma_start = perf_counter()
    results = collection.query(
        query_embeddings=query_embeddings,
        n_results=top_k,
        where={"document_id": document_id},
        include=["documents", "metadatas", "distances"],
    )
    chroma_ms = (perf_counter() - t_chroma_start) * 1000

    best_by_key: dict[tuple[int | None, int | None, str], dict] = {}
    all_docs = results.get("documents") or []
    all_metas = results.get("metadatas") or []
    all_dists = results.get("distances") or []

    for docs, metas, dists in zip(all_docs, all_metas, all_dists):
        for text, metadata, distance in zip(docs, metas, dists):
            page_num = metadata.get("page_number")
            chunk_idx = metadata.get("chunk_index")
            dist_val = float(distance)
            key = (page_num, chunk_idx, text)
            existing = best_by_key.get(key)
            if existing is None or dist_val < existing["distance"]:
                best_by_key[key] = {
                    "page_number": page_num,
                    "chunk_index": chunk_idx,
                    "text": text,
                    "distance": round(dist_val, 4),
                }

    matches = sorted(best_by_key.values(), key=lambda item: item["distance"])[:top_k]
    return matches, embedding_ms, chroma_ms


def search_document_chunks(
    document_id: int, query: str | list[str], top_k: int = 3
) -> list[dict]:
    """Search ChromaDB for the most relevant chunks in a specific document."""
    matches, _, _ = search_document_chunks_timed(
        document_id=document_id, query=query, top_k=top_k
    )
    return matches
