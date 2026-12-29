# Topic 6, part 1: INGEST = prepare documents so they can be searched.
# Runs once (and again whenever the documents change).
#
#   knowledge/*.md → load → split into chunks → embed → store in Qdrant
#
#   load    read every file, remember its name (the "source", used for citations)
#   split   cut into small chunks: a model can't read everything, and small chunks match better
#   embed   turn each chunk into a vector (1536 numbers that capture its meaning)
#   store   save vectors + text in Qdrant, so we don't pay to embed again on every restart

from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client.models import Distance, PointStruct, VectorParams

from core import config
from core.models import make_embeddings
from rag.database import get_client

CHUNK_SIZE = 500  # characters per chunk (~100 words)
CHUNK_OVERLAP = 80  # chunks share a little text, so a sentence cut in half isn't lost


def load_documents(folder=config.KNOWLEDGE_DIR):
    """Read every .md / .txt file (except README) into a Document with its file name."""
    documents = []
    for path in sorted(Path(folder).glob("*")):
        if path.suffix in (".md", ".txt") and path.name.lower() != "readme.md":
            text = path.read_text(encoding="utf-8")
            documents.append(Document(page_content=text, metadata={"source": path.name}))
    return documents


def split_documents(documents):
    """Cut documents into chunks. Tries to cut at headings/paragraphs first, then lines."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n## ", "\n\n", "\n", " "],  # best places to cut, in order
    )
    return splitter.split_documents(documents)  # each chunk keeps its "source"


def build_index(embeddings=None, folder=config.KNOWLEDGE_DIR):
    """Load → split → embed → store in Qdrant. Returns a small report."""
    chunks = split_documents(load_documents(folder))
    embeddings = embeddings or make_embeddings()

    # One API call embeds all chunks: a list of vectors, same order as the chunks.
    vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])

    client = get_client()
    collection = config.QDRANT_COLLECTION

    # Start fresh: drop ONLY our own collection, then create it again.
    # size = numbers per vector (must match the embedding model); COSINE = compare by meaning.
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE),
    )

    # One point per chunk: id + vector + payload (text and source, returned by searches).
    points = [
        PointStruct(
            id=i,
            vector=vector,
            payload={"text": chunk.page_content, "source": chunk.metadata["source"]},
        )
        for i, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
    ]
    client.upsert(collection_name=collection, points=points)

    files = sorted({chunk.metadata["source"] for chunk in chunks})
    return {"files": files, "chunks": len(chunks), "collection": collection}
