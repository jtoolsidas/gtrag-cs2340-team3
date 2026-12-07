
from datasets.models import DocumentChunk
from datasets.services.text_chunker import split_text


def save_document_chunks(document):
    """
    Split a document's extracted text and save its chunks.
    """
    if not document.extracted_text.strip():
        raise ValueError("The document has no extracted text.")

    chunks = split_text(document.extracted_text)

    return replace_document_chunks(document, chunks)


def replace_document_chunks(document, chunks):
    """Replace a document's saved chunks with the supplied text segments."""
    if not chunks:
        raise ValueError("No chunks could be created.")

    # Replace old chunks if the document is processed again.
    DocumentChunk.objects.filter(document=document).delete()

    DocumentChunk.objects.bulk_create([
        DocumentChunk(
            document=document,
            content=content,
            chunk_index=index,
        )
        for index, content in enumerate(chunks)
    ])

    return len(chunks)
