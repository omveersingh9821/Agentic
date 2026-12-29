from langchain_core.embeddings import DeterministicFakeEmbedding

from rag.ingest import build_index, load_documents, split_documents
from rag.retriever import search

# No real embedding model or cloud database: tests use a fake embedding model
# and an in-RAM Qdrant (QDRANT_URL=":memory:" is set in conftest.py).
FAKE = DeterministicFakeEmbedding(size=8)


def test_loads_knowledge_files_but_not_readme():
    names = [d.metadata["source"] for d in load_documents()]
    assert "refunds.md" in names
    assert "README.md" not in names


def test_chunks_are_small_and_keep_their_source():
    chunks = split_documents(load_documents())
    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk.page_content) <= 500
        assert chunk.metadata["source"].endswith(".md")


def test_build_and_search_in_qdrant():
    report = build_index(FAKE)
    assert report["chunks"] > 0

    results = search("refund", k=2, embeddings=FAKE)
    assert len(results) == 2
    assert results[0]["source"].endswith(".md")
    assert results[0]["text"]
