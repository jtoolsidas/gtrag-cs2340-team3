
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from datasets.models import Document
from datasets.services.vector_store import index_chunks, search_chunks

# Find the document you uploaded successfully.
document = Document.objects.get(title="tester")

# Index its existing chunks in ChromaDB.
count = index_chunks(document)
print(f"Indexed {count} chunks from '{document.title}'.")

# Ask a question relevant to your document.
question = input("\nEnter a question about your document: ")

results = search_chunks(
    question,
    limit=3,
    dataset_id=document.dataset_id,
)

print("\nMost relevant chunks:")

for result in results:
    print(f"\nDocument: {result['title']}")
    print(f"Chunk: {result['chunk_index']}")
    print(f"Distance: {result['distance']:.4f}")
    print(result["content"][:500])
