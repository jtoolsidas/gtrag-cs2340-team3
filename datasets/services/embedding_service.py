import math
import os
import time

from datasets.services.api_providers import ProviderUnavailable, post_json

DEFAULT_EMBEDDING_MODEL = "gemini/gemini-embedding-001"
BATCH_SIZE = 50


def _normalize(vector):
    values = [float(x) for x in vector]
    norm = math.sqrt(sum(x * x for x in values))
    if norm == 0:
        return values
    return [x / norm for x in values]


def _embed_batch(model, batch):
    for attempt in range(2):
        try:
            data = post_json(model, "embeddings", {"input": batch}, 60)
            break
        except ProviderUnavailable as error:
            if attempt == 1:
                raise RuntimeError(
                    "The embedding provider is temporarily unavailable. "
                    "Please try again."
                ) from error
            time.sleep(3)

    items = data["data"]

    # Some providers omit "index"; the order of "data" matches the input.
    if all("index" in item for item in items):
        items = sorted(items, key=lambda item: item["index"])

    if len(items) != len(batch):
        raise RuntimeError(
            "The embedding provider returned {} vectors for {} texts.".format(
                len(items), len(batch)
            )
        )

    return [_normalize(item["embedding"]) for item in items]


def generate_embeddings(texts):
    """
    Convert a list of text strings into numerical vectors using an
    embeddings API (no local model, no PyTorch/ONNX download).
    """
    if not texts:
        return []

    model = os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
    texts = list(texts)
    embeddings = []

    for start in range(0, len(texts), BATCH_SIZE):
        embeddings.extend(_embed_batch(model, texts[start:start + BATCH_SIZE]))

    return embeddings