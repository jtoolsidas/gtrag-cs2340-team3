from pathlib import Path

from datasets.services.document_processor import extract_uploaded_text
from datasets.services.embedding_service import generate_embeddings
from datasets.services.text_chunker import split_text
from datasets.services.text_cleaner import clean_text
from datasets.services.vector_store import search_chunks

MAX_UPLOAD_COUNT = 3
MAX_UPLOAD_SIZE = 5 * 1024 * 1024
MAX_TOTAL_UPLOAD_SIZE = 10 * 1024 * 1024
MAX_EXTRACTED_TEXT_LENGTH = 200_000


def _read_uploaded_documents(uploaded_files):
    if len(uploaded_files) > MAX_UPLOAD_COUNT:
        raise ValueError(f"Upload no more than {MAX_UPLOAD_COUNT} files at once.")

    total_size = sum(uploaded_file.size for uploaded_file in uploaded_files)
    if total_size > MAX_TOTAL_UPLOAD_SIZE:
        raise ValueError("The combined upload size cannot exceed 10 MB.")

    documents = []
    extracted_length = 0

    for uploaded_file in uploaded_files:
        if uploaded_file.size > MAX_UPLOAD_SIZE:
            raise ValueError(
                f'"{uploaded_file.name}" exceeds the 5 MB per-file limit.'
            )

        filename = Path(uploaded_file.name).name
        if Path(filename).suffix.lower() not in {".pdf", ".txt"}:
            raise ValueError(
                f'"{filename}" is not supported. Upload a PDF or TXT file.'
            )

        content = uploaded_file.read(MAX_UPLOAD_SIZE + 1)
        if len(content) > MAX_UPLOAD_SIZE:
            raise ValueError(
                f'"{filename}" exceeds the 5 MB per-file limit.'
            )

        try:
            text = clean_text(extract_uploaded_text(uploaded_file, content))
        except Exception as error:
            raise ValueError(
                f'Could not read "{filename}": {error}'
            ) from error
        extracted_length += len(text)
        if extracted_length > MAX_EXTRACTED_TEXT_LENGTH:
            raise ValueError(
                "The combined extracted text cannot exceed 200,000 characters."
            )

        chunks = split_text(text)
        if not chunks:
            raise ValueError(f'No searchable text was found in "{filename}".')

        documents.extend(
            (filename, chunk_index, chunk)
            for chunk_index, chunk in enumerate(chunks)
        )

    return documents


def search_with_uploaded_documents(
    query, uploaded_files, dataset_id=None, limit=3
):
    """Search persistent dataset chunks and non-persistent upload chunks."""
    results = (
        search_chunks(query, limit=limit, dataset_id=dataset_id)
        if dataset_id is not None
        else []
    )

    if not uploaded_files:
        return results

    documents = _read_uploaded_documents(uploaded_files)
    embeddings = generate_embeddings(
        [query] + [content for _, _, content in documents]
    )
    query_embedding = embeddings[0]

    for (filename, chunk_index, content), embedding in zip(
        documents, embeddings[1:]
    ):
        similarity = sum(
            query_value * chunk_value
            for query_value, chunk_value in zip(query_embedding, embedding)
        )
        results.append(
            {
                "content": content,
                "title": filename,
                "document_id": None,
                "chunk_index": chunk_index,
                "source_url": "",
                "distance": 1.0 - similarity,
                "temporary_upload": True,
            }
        )

    return sorted(results, key=lambda result: result["distance"])[:limit]
