# Topic 6: connection to the Qdrant vector database.
# Qdrant stores "points": each point = an id + a vector + a payload (any extra data).
# We store one point per chunk: vector = its embedding, payload = its text and source file.
#
#   collection "skynest_policies"
#     point 0: vector [0.12, -0.40, ...]  payload {"text": "## Pets ...", "source": "baggage.md"}
#     point 1: vector [...]               payload {...}

from qdrant_client import QdrantClient

from core import config

_client = None  # one connection, reused


def get_client():
    """Connect to Qdrant Cloud (or an in-RAM Qdrant for tests)."""
    global _client
    if _client is None:
        if config.QDRANT_URL == ":memory:":
            _client = QdrantClient(":memory:")
        else:
            _client = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=30)
    return _client
