# All settings live here. They come from the .env file.

import os

from dotenv import load_dotenv

# Read the .env file and put its values into the environment.
# This includes ANTHROPIC_API_KEY and ANTHROPIC_BASE_URL.
load_dotenv()

MODEL = os.getenv("AGENTIC_MODEL", "claude-opus-5-5")
MAX_TOKENS = int(os.getenv("AGENTIC_MAX_TOKENS", "1024"))

# If the main model fails, try these in order (different providers = safer).
# In .env: AGENTIC_FALLBACK_MODELS=gpt-5.5,gemini/gemini-3.1-flash-lite-preview
FALLBACK_MODELS = os.getenv(
    "AGENTIC_FALLBACK_MODELS", "gpt-5.5,gemini/gemini-3.1-flash-lite-preview"
).split(",")

# Proxy details (used for every provider)
API_KEY = os.getenv("ANTHROPIC_API_KEY")
BASE_URL = os.getenv("ANTHROPIC_BASE_URL")

# Where conversations are saved (Topic 2). ":memory:" = RAM only, used by tests.
MEMORY_DB = os.getenv("AGENTIC_MEMORY_DB", "data/memory.sqlite")

# RAG (Topic 6)
EMBEDDING_MODEL = os.getenv("AGENTIC_EMBEDDING_MODEL", "text-embedding-3-small")
KNOWLEDGE_DIR = os.getenv("AGENTIC_KNOWLEDGE_DIR", "knowledge")

# Qdrant vector database (Topic 6). Credentials live in .env, never in git.
# ":memory:" = a temporary in-RAM Qdrant, used by tests.
QDRANT_URL = os.getenv("QDRANT_URL") or os.getenv("CLUSTER_END_POINT")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or os.getenv("VECTOR_DB")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "skynest_policies")

# Where traces are saved (Topic 9). ":memory:" = RAM only, used by tests.
TRACES_DB = os.getenv("AGENTIC_TRACES_DB", "data/traces.sqlite")

# Which tracing backends are on (Topic 9). Comma-separated, any of:
#   local      our own tracer → data/traces.sqlite, /traces-ui
#   langfuse   Langfuse cloud (needs LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL)
#   langsmith  LangSmith (needs LANGSMITH_API_KEY)
# Switching provider = change this line in .env. No code changes.
TRACING = [name.strip() for name in os.getenv("AGENTIC_TRACING", "local").split(",") if name]

# The model that grades answers in evals (Topic 10). Default: same as the main model.
JUDGE_MODEL = os.getenv("AGENTIC_JUDGE_MODEL", MODEL)

# Guardrails (Topic 11)
MAX_INPUT_CHARS = int(os.getenv("AGENTIC_MAX_INPUT_CHARS", "2000"))
RATE_LIMIT_PER_MINUTE = int(os.getenv("AGENTIC_RATE_LIMIT_PER_MINUTE", "10"))
GUARD_MODEL = os.getenv("AGENTIC_GUARD_MODEL", MODEL)  # model that classifies risky input

# Deployment (Topic 12)
# API keys that callers must send in the X-API-Key header. Comma-separated, so you can
# give each app its own key and remove one without breaking the others.
# Empty = no login needed (fine on your laptop, never on a public server).
API_KEYS = [key.strip() for key in os.getenv("AGENTIC_API_KEYS", "").split(",") if key.strip()]
# Websites (other domains) allowed to call this API from a browser. Empty = none.
CORS_ORIGINS = [o.strip() for o in os.getenv("AGENTIC_CORS_ORIGINS", "").split(",") if o.strip()]
