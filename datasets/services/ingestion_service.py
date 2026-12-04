from datasets.services.chunk_service import save_document_chunks
from datasets.services.document_processor import extract_text
from datasets.services.text_cleaner import clean_text
from datasets.services.vector_store import index_chunks

from datasets.services.webpage_processor import extract_webpage_data


def ingest_document(document):
    """Extract, clean, chunk, and index a document from its configured source."""

    if document.source_type == "file":
        if not document.file:
            raise ValueError("This document has no uploaded file.")

        extracted_text = extract_text(document.file.path)

    elif document.source_type == "url":
        if not document.source_url:
            raise ValueError("This document has no source URL.")

        webpage = extract_webpage_data(document.source_url)

        # Save the actual webpage title.
        document.title = webpage["title"]
        extracted_text = webpage["text"]

    else:
        raise ValueError(f"Unsupported source type: {document.source_type}")

    document.extracted_text = clean_text(extracted_text)

    document.save(update_fields=["title", "extracted_text"])

    chunk_count = save_document_chunks(document)
    index_chunks(document)

    return chunk_count
