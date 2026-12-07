import os
import re

import chromadb
from django.conf import settings

from datasets.services.embedding_service import generate_embeddings


CALENDAR_TERM_PATTERN = re.compile(
    r"\b(Spring|Summer|Fall)\s+(20\d{2})\b",
    re.IGNORECASE,
)

# Store Chroma's persistent database in the project directory.
# Built from BASE_DIR (not a relative path) so it resolves the same way
# no matter which working directory the web server starts in.
# Set CHROMA_DB_PATH to override.
CHROMA_DB_PATH = os.environ.get(
    "CHROMA_DB_PATH",
    str(settings.BASE_DIR / "chroma_db"),
)

client = chromadb.PersistentClient(path=CHROMA_DB_PATH)

collection = client.get_or_create_collection(
    name="dataset_chunks",
    metadata={"hnsw:space": "cosine"},
)


def index_chunks(document):
    """
    Generate embeddings and save a document's chunks to ChromaDB.
    """
    chunks = list(document.chunks.order_by("chunk_index"))

    if not chunks:
        raise ValueError("This document has no chunks to index.")

    texts = [chunk.content for chunk in chunks]
    embeddings = generate_embeddings(texts)

    collection.delete(where={"document_id": document.id})
    collection.upsert(
        ids=[f"document_{document.id}_chunk_{chunk.chunk_index}" for chunk in chunks],
        documents=texts,
        embeddings=embeddings,
        metadatas=[
            {
                "document_id": document.id,
                "chunk_index": chunk.chunk_index,
                "title": document.title,
                "dataset_id": document.dataset_id,
                "source_url": document.source_url,
            }
            for chunk in chunks
        ],
    )

    return len(chunks)


def delete_dataset_vectors(dataset_id):
    """Remove all Chroma entries belonging to a dataset."""
    collection.delete(where={"dataset_id": dataset_id})


def clear_vector_store():
    """Remove all indexed chunks without deleting the source documents."""
    ids = collection.get(include=[])["ids"]
    if ids:
        collection.delete(ids=ids)


def search_chunks(query, limit=3, dataset_id=None):
    """
    Find the most semantically relevant chunks for a question.
    """
    query_embedding = generate_embeddings([query])[0]

    where = {"dataset_id": dataset_id} if dataset_id is not None else None
    collection_count = collection.count()

    if collection_count:
        query_options = {
            "query_embeddings": [query_embedding],
            "n_results": min(limit, collection_count),
            "where": where,
            "include": ["documents", "metadatas", "distances"],
        }

        term_match = CALENDAR_TERM_PATTERN.search(query)
        if term_match:
            term = "{} {}".format(
                term_match.group(1).capitalize(),
                term_match.group(2),
            )
            # Calendar exports use this label to keep adjacent terms out of results.
            query_options["where_document"] = {
                "$contains": "Term: {}".format(term)
            }

        results = collection.query(**query_options)
    else:
        results = {
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }

    matches = []

    for content, metadata, distance in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        matches.append({
            "content": content,
            "title": metadata["title"],
            "document_id": metadata["document_id"],
            "chunk_index": metadata["chunk_index"],
            "source_url": metadata.get("source_url", ""),
            "distance": distance,
        })

    return matches