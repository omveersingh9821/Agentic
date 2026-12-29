# Topic 6, part 2: RETRIEVE = find the chunks most related to a question.
#
#   question → embed → Qdrant compares it with every stored vector → top k most similar chunks
#
# "Similar" = cosine similarity: 1.0 = same meaning, 0 = unrelated.
# That's why "puppy" finds "dogs": different words, close meaning.

from core import config
from core.models import make_embeddings
from rag.database import get_client
from rag.ingest import build_index


def search(query, k=3, embeddings=None):
    """The k chunks closest in meaning to the query, with their source and score."""
    client = get_client()
    collection = config.QDRANT_COLLECTION
    embeddings = embeddings or make_embeddings()

    # First use: nothing stored yet, so build the collection now.
    if not client.collection_exists(collection):
        build_index(embeddings)

    vector = embeddings.embed_query(query)
    hits = client.query_points(collection_name=collection, query=vector, limit=k).points
    return [
        {"source": hit.payload["source"], "score": round(hit.score, 3), "text": hit.payload["text"]}
        for hit in hits
    ]
