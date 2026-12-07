import math

# Load the embedding function once and reuse it.
# The import is done lazily so Django can still start if chromadb's
# embedding utilities are unavailable.
_embedding_function = None


def get_embedding_model():
    global _embedding_function

    if _embedding_function is None:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        # Runs all-MiniLM-L6-v2 on ONNX Runtime instead of PyTorch,
        # which keeps the install small enough for PythonAnywhere.
        _embedding_function = DefaultEmbeddingFunction()

    return _embedding_function


def _normalize(vector):
    values = [float(x) for x in vector]
    norm = math.sqrt(sum(x * x for x in values))
    if norm == 0:
        return values
    return [x / norm for x in values]


def generate_embeddings(texts):
    """
    Convert a list of text strings into numerical vectors.
    """
    if not texts:
        return []

    model = get_embedding_model()

    embeddings = model(list(texts))

    return [_normalize(vector) for vector in embeddings]