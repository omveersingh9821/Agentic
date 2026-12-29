# Topic 6 — RAG (Retrieval-Augmented Generation)

**Code:** `src/rag/database.py` (Qdrant), `src/rag/ingest.py`, `src/rag/retriever.py`, `src/agents/rag_agent.py`, `search_docs` in `src/tools/langchain_tools.py` · **Documents:** `knowledge/` · **Endpoints:** `POST /rag/ingest`, `POST /rag/search`, `POST /rag/ask` · **Tests:** `tests/test_rag.py`

Also see your `RAG_Theory_and_Interview_Notes.pdf` for deeper theory.

## 1. What is it?

A model only knows what it was trained on. It has **never seen your company's documents**, and it doesn't know anything newer than its training. Ask it "What's SkyNest Air's pet fee?" and it will either refuse or **make something up**.

RAG fixes this in three steps:
1. **Retrieve**: find the parts of *your* documents that relate to the question.
2. **Augment**: paste those parts into the prompt.
3. **Generate**: the model answers **from that text**, and cites it.

It's an open-book exam: the model doesn't need to memorize the book, just find the right page.

## 2. Why do we need it?

| Problem | How RAG helps |
|---|---|
| Model doesn't know private data | Your documents are given to it at question time |
| Hallucination ("making things up") | Answer is grounded in real text, with sources to check |
| Knowledge goes out of date | Update a file, re-ingest. No retraining |
| Can't put everything in the prompt | Only the few relevant chunks are sent: cheaper, faster, more focused |
| "Where did that come from?" | Every answer cites its source file |

## 3. Visualize it

### Two phases: ingest once, then query many times

```mermaid
flowchart LR
    subgraph Ingest["1. INGEST (once, or when files change): POST /rag/ingest"]
        direction LR
        F[knowledge/*.md] --> L[load] --> S[split into chunks] --> E[embed<br/>text → vector] --> DB[(Qdrant<br/>collection: skynest_policies)]
    end
    subgraph Query["2. QUERY (every question): POST /rag/ask"]
        direction LR
        Q[question] --> QE[embed] --> R[find closest<br/>chunks] --> P[prompt =<br/>rules + chunks + question] --> M[model] --> A[answer + sources]
    end
    DB -.-> R
    style DB fill:#d8f3dc,stroke:#2d6a4f
```

### What "embedding" means

An embedding model turns text into a **vector**: a list of numbers (1536 for `text-embedding-3-small`) that captures **meaning**. Texts with similar meaning get vectors that point the same way.

```mermaid
flowchart LR
    A["'can my puppy fly with me?'"] --> VA["[0.12, -0.40, 0.88, ...]"]
    B["'Dogs and cats up to 8 kg may travel in the cabin'"] --> VB["[0.10, -0.37, 0.91, ...]"]
    C["'Refunds go back within 7 days'"] --> VC["[-0.55, 0.20, 0.03, ...]"]
    VA -. "similar: 0.49" .- VB
    VA -. "far: 0.22" .- VC
```

"puppy" ≠ "dogs" as words, but their meanings are close. Keyword search would miss this; **semantic search** finds it. (Real numbers from our test: pets chunk 0.491, refunds chunk 0.22.)

### Classic RAG vs agentic RAG

```mermaid
flowchart TB
    subgraph C["Classic RAG (mode: classic)"]
        direction LR
        c1[question] --> c2[ALWAYS search once] --> c3[answer]
    end
    subgraph A["Agentic RAG (mode: agent)"]
        direction LR
        a1[question] --> a2{agent decides}
        a2 -- "policy question" --> a3[search_docs] --> a2
        a2 -- "math needed" --> a4[calculator] --> a2
        a2 -- "enough info" --> a5[answer]
    end
```

## 4. How the code works

### a) Ingest: `rag/ingest.py`
```python
documents = load_documents()        # each file → Document(text, metadata={"source": "baggage.md"})
chunks = split_documents(documents) # RecursiveCharacterTextSplitter: 500 chars, 80 overlap
vectors = embeddings.embed_documents([c.page_content for c in chunks])  # ← costs a little

client.create_collection("skynest_policies",
    vectors_config=VectorParams(size=1536, distance=Distance.COSINE))
client.upsert("skynest_policies", points=[
    PointStruct(id=i, vector=v, payload={"text": chunk_text, "source": "baggage.md"}), ...])
```
- **Why split?** Whole documents are too long and too mixed. A small chunk about pets matches a pet question much better than a whole file about baggage + pets.
- **Overlap** keeps a sentence that falls on a boundary in both chunks.
- **`separators=["\n## ", "\n\n", "\n", " "]`**: cut at headings first, then paragraphs. Chunks stay meaningful.
- **`source` metadata** travels with every chunk. That's how we cite.

### b) Retrieve: `rag/retriever.py`
```python
store.similarity_search_with_score(query, k=3)  # embed the query, return the 3 closest chunks
```
The question is embedded, and Qdrant returns the 3 closest points with their payload. If our collection doesn't exist yet, it's built automatically.

### Where the vectors live: Qdrant (`rag/database.py`)

**Qdrant** is a **vector database**: a database built to store vectors and find the closest ones fast, even among millions.

```mermaid
flowchart LR
    subgraph Q["Qdrant Cloud"]
        direction TB
        C1[(documents)]
        C2[(news_articles)]
        C3[("skynest_policies ← ours")]
    end
    I[ingest.py] -- "create + upsert points" --> C3
    R[retriever.py] -- "query_points(vector, limit=3)" --> C3
    style C3 fill:#d8f3dc,stroke:#2d6a4f
```

Words you'll see:
| Qdrant word | Means | In our code |
|---|---|---|
| **Collection** | A table of vectors (all the same size) | `skynest_policies` |
| **Point** | One row: `id` + `vector` + `payload` | One chunk |
| **Payload** | Extra data stored with the vector, returned by searches | `{"text": ..., "source": "baggage.md"}` |
| **Distance** | How "closeness" is measured | `COSINE` (by meaning) |
| **`query_points`** | "Give me the k points closest to this vector" | `retriever.search()` |

Why a vector DB instead of keeping vectors in a Python list or a file?
- **Speed at scale**: it uses an index (HNSW) so search stays fast with millions of points, instead of comparing against every vector.
- **Shared**: every server copy and every teammate searches the same data.
- **Filters**: e.g. "closest chunks *where source = baggage.md*" in one query.
- **Survives restarts** with nothing to rebuild.

Our cluster also holds other collections (`documents`, `news_articles`). `/rag/ingest` deletes and recreates **only** `skynest_policies`.

Credentials (`CLUSTER_END_POINT` = URL, `VECTOR_DB` = API key; `QDRANT_URL` / `QDRANT_API_KEY` also work) live in `.env` and never go to git. Tests use an **in-RAM Qdrant** (`QDRANT_URL=":memory:"` in `tests/conftest.py`), so they never touch the cloud.

We use the official **`qdrant-client`** directly. (`langchain-qdrant` exists too, but it pins an older client that didn't match our server version 1.20.)

### c) Generate: `agents/rag_agent.py`

**The prompt rules are half of RAG's quality:**
```python
RAG_RULES = (
    "Answer using ONLY the provided SkyNest Air documents. "
    "If the documents don't contain the answer, say you don't know. Never guess. "
    "End with the sources you used"
)
```
- **Classic** (`rag_answer`): search → put chunks in the prompt → one model call.
- **Agentic** (`run_rag_agent`): `search_docs` is just another tool. The agent picks the search words, can search more than once, and can use `calculator` too.

## 5. Try it

```
uv run fastapi dev src/api.py
```
1. `POST /rag/ingest` → `{"files": [...], "chunks": 6}`
2. `POST /rag/search` → `{"query": "can my puppy fly with me?"}`: see the chunks and scores (no model answer, just retrieval)
3. `POST /rag/ask` → `{"question": "Can I bring my 6 kg cat in the cabin, and how much?", "mode": "classic"}`
4. `POST /rag/ask` → `{"question": "I have 12,000 NestPoints. How much off is that, and what's the max on a ₹6,000 Saver fare?"}` (agent mode: search + math)
5. Ask something **not** in the documents: `"Does SkyNest serve vegetarian meals?"` → it should say it doesn't know.
6. Add your own `.md` file to `knowledge/`, call `/rag/ingest` again, and ask about it.

## 6. Live results when built

| Question | Mode | Result |
|---|---|---|
| 6 kg cat in the cabin? | classic | "Yes, if cat + carrier ≤ 8 kg… ₹2,500 per flight. Sources: baggage.md" ✅ |
| Vegetarian meals? | classic | "I don't know… none of the documents mention meals" ✅ (no hallucination) |
| 12,000 points, max on ₹6,000 fare? | agent | Searched once, did the math: "₹3,000, exactly the 50% max. Sources: loyalty.md" ✅ |
| Flight delayed 4 hours? (GPT) | agent | "Free rebooking or full refund within 7 working days. Sources: refunds.md" ✅ |
| 5 extra kg bought online? | classic | "₹1,500 (5 × ₹300)", plus the airport price for comparison ✅ |

## 7. When to use / when not

✅ Use RAG when:
- Answers must come from **your own** content: policies, manuals, docs, tickets, wikis.
- Content **changes** often (re-ingest, no retraining).
- You need **citations** / trust.
- The content is **too big** for one prompt.

❌ Don't use it when:
- The content is **small**: just put the whole thing in the prompt (simpler, and today's models have huge context windows). Our 3 files would fit easily. We use RAG here to *learn* it.
- The data is **structured** (orders, prices in a database): give the agent a **SQL/API tool** instead. Don't embed tables.
- You need **live** data (weather, stock): use a tool that calls an API.
- You want to change the model's **style or behavior**: that's prompting or fine-tuning, not RAG.

## 8. Alternatives and upgrades

| Option | What | When |
|---|---|---|
| **Long context** | Put all documents in the prompt (+ prompt caching to cut cost) | Small/medium document sets |
| **Fine-tuning** | Train the model on your data | Style/format, not facts that change |
| **Tools / SQL** | Agent queries a database or API | Structured or live data |
| **Keyword search (BM25)** | Exact-word matching | Codes, names, IDs ("error E-4021") |
| **Hybrid search** | Keyword + semantic, merged | Production default: best of both |
| **Re-ranking** | Fetch 20 chunks, a re-ranker model picks the best 3 | Better precision |
| **Other vector DBs** | Chroma (local, simple), pgvector (inside Postgres), Pinecone, Weaviate | pgvector if you already run Postgres; Chroma for quick local demos |
| **Contextual retrieval** | Add a 1-line summary of the document to each chunk before embedding | Chunks that make no sense alone |
| **GraphRAG** | Build a knowledge graph of entities and relations | "How is X connected to Y" questions |

## 9. Limits of our version

- Re-ingest **deletes and rebuilds** the whole collection. Fine for 6 chunks; big sets need "update only changed files" (stable ids per chunk + upsert).
- No **keyword** search: an exact code like "E-4021" may be missed. Hybrid search fixes it.
- Re-ingest rebuilds everything (no "only changed files").
- Retrieval quality isn't **measured** yet. That's Topic 10 (evals): "for question X, did we retrieve the right chunk?"

## 10. Common mistakes

1. **No "say I don't know" rule** → the model fills gaps with guesses.
2. **Chunks too big** (whole pages) → poor matches. **Too small** (one line) → no context.
3. **Forgetting metadata** → no citations.
4. **Changing the embedding model** without re-ingesting → old and new vectors don't match.
5. **Judging by vibes**: RAG needs evals for both retrieval and answers.

## 11. Check yourself

1. Why did "can my puppy fly?" find the pets chunk without the word "dog"?
2. What does storing vectors in Qdrant save us from repeating on every restart?
3. When is classic RAG enough, and when do you want agentic RAG?
4. Our 3 documents are tiny. What would you do instead of RAG for them, and why do we use RAG anyway?
5. A user asks for their *order status*. RAG, or something else?

**My notes:**
