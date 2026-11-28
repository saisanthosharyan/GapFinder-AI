from functools import lru_cache
from pathlib import Path

import chromadb

from app.services.embedding_service import generate_embeddings


VECTOR_STORE_PATH = Path(__file__).resolve().parents[2] / "data" / "chroma"
COLLECTION_NAME = "gapfinder_material_chunks"


@lru_cache(maxsize=1)
def get_chroma_collection():
    """Create or reuse the persistent ChromaDB collection."""

    VECTOR_STORE_PATH.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(
        path=str(VECTOR_STORE_PATH)
    )

    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def index_material_chunks(
    user_id: str,
    material_id: str,
    chunks: list[dict],
) -> int:
    """Generate embeddings and persist material chunks."""

    if not user_id or not material_id:
        raise ValueError("User ID and material ID are required.")

    if not chunks:
        return 0

    for chunk in chunks:
        if not isinstance(chunk, dict):
            raise ValueError("Every chunk must be a dictionary.")

        if not isinstance(chunk.get("text"), str) or not chunk["text"].strip():
            raise ValueError("Every chunk must contain non-empty text.")

        if not isinstance(chunk.get("page_number"), int) or isinstance(chunk.get("page_number"), bool) or chunk["page_number"] < 1:
            raise ValueError("Every chunk must have a valid page number.")

        if not isinstance(chunk.get("chunk_index"), int) or isinstance(chunk.get("chunk_index"), bool) or chunk["chunk_index"] < 0:
            raise ValueError("Every chunk must have a valid chunk index.")

    texts = [chunk["text"] for chunk in chunks]
    embeddings = generate_embeddings(texts)

    ids = [
        f"{user_id}_{material_id}_page_{chunk['page_number']}_chunk_{chunk['chunk_index']}"
        for chunk in chunks
    ]

    metadatas = [
        {
            "user_id": str(user_id),
            "material_id": str(material_id),
            "page_number": chunk["page_number"],
            "chunk_index": chunk["chunk_index"],
        }
        for chunk in chunks
    ]

    collection = get_chroma_collection()

    collection.upsert(
        ids=ids,
        documents=texts,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    return len(chunks)


def search_material_chunks(
    user_id: str,
    material_id: str,
    query: str,
    top_k: int = 5,
) -> list[dict]:
    """Search only chunks belonging to the requested student and material."""

    if not user_id or not material_id:
        raise ValueError("User ID and material ID are required.")

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query must not be empty.")

    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise ValueError("top_k must be a positive integer.")

    collection = get_chroma_collection()

    if collection.count() == 0:
        return []

    query_embedding = generate_embeddings([query])[0]

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, collection.count()),
        where={
            "$and": [
                {"user_id": str(user_id)},
                {"material_id": str(material_id)},
            ]
        },
        include=["documents", "metadatas", "distances"],
    )

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    return [
        {
            "text": document,
            "page_number": metadata["page_number"],
            "chunk_index": metadata["chunk_index"],
            "distance": distance,
        }
        for document, metadata, distance in zip(
            documents,
            metadatas,
            distances,
        )
    ]
def delete_material_chunks(user_id: str, material_id: str) -> int:
    """Delete all indexed chunks belonging to one student's material."""

    if not user_id or not material_id:
        raise ValueError("User ID and material ID are required.")

    collection = get_chroma_collection()

    existing = collection.get(
        where={
            "$and": [
                {"user_id": str(user_id)},
                {"material_id": str(material_id)},
            ]
        },
        include=[],
    )

    ids = existing.get("ids", [])

    if ids:
        collection.delete(ids=ids)

    return len(ids)


def replace_material_chunks(
    user_id: str,
    material_id: str,
    chunks: list[dict],
) -> int:
    """Replace a material's vector index without deleting it prematurely."""

    if not user_id or not material_id:
        raise ValueError("User ID and material ID are required.")

    # Index new chunks first. If indexing fails, existing chunks remain.
    indexed_count = index_material_chunks(
        user_id,
        material_id,
        chunks,
    )

    collection = get_chroma_collection()

    existing = collection.get(
        where={
            "$and": [
                {"user_id": str(user_id)},
                {"material_id": str(material_id)},
            ]
        },
        include=[],
    )

    expected_ids = {
        (
            f"{user_id}_{material_id}_page_"
            f"{chunk['page_number']}_chunk_{chunk['chunk_index']}"
        )
        for chunk in chunks
    }

    stale_ids = [
        chunk_id
        for chunk_id in existing.get("ids", [])
        if chunk_id not in expected_ids
    ]

    if stale_ids:
        collection.delete(ids=stale_ids)

    return indexed_count
