
from sentence_transformers import SentenceTransformer

# Load the model once and reuse it.
_model = None


def get_embedding_model():
    global _model

    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")

    return _model


def generate_embeddings(texts):
    """
    Convert a list of text strings into numerical vectors.
    """
    if not texts:
        return []

    model = get_embedding_model()

    embeddings = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    return embeddings.tolist()
