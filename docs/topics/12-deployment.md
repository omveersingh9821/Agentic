# Topic 12 — Deployment (from your laptop to a real server)

**Code:** `src/core/auth.py` (API-key login), `/ready` + CORS in `src/api.py`, `Dockerfile`, `.dockerignore`, `docker-compose.yml` · **Tests:** `tests/test_deployment.py`

## 1. What is it?

Until now the agent ran with `uv run fastapi dev` on your laptop: only you could reach it, it reloaded on every save, and anyone on your network could call it without a password.

**Deploying** means running it somewhere other people (or other apps) can use it, **safely and reliably**:

```
your laptop (dev)                         a server (production)
─────────────────                         ─────────────────────
fastapi dev, auto-reload          →       fastapi run, in a container
no login                          →       API key on every request
secrets in .env file              →       secrets in the platform's settings
"it works on my machine"          →       the same container image everywhere
you notice when it breaks         →       health checks restart it, traces show why
```

## 2. Why do we need it?

| Without these steps | Risk |
|---|---|
| No login | Anyone who finds the URL spends **your** model money |
| Secrets inside the image or code | One leaked image = leaked keys |
| "Works on my machine" | Different Python or package versions break it on the server |
| No health check | It hangs and nobody notices; the platform can't restart it |
| Running as root | One bug in the app = full control of the container |
| Data inside the container | A restart wipes conversations and traces |

## 3. Visualize it

### What happens to a request in production

```mermaid
flowchart LR
    U[app / user] -- "HTTPS + X-API-Key" --> LB[hosting platform<br/>load balancer, TLS]
    LB --> C["container: fastapi run<br/>(non-root user)"]
    C --> AUTH{"API key ok?"}
    AUTH -- no --> E[401]
    AUTH -- yes --> RL{"rate limit<br/>(Topic 11)"}
    RL --> AG["agents<br/>(Topics 0–11)"]
    AG --> P[LiteLLM proxy → models]
    AG --> Q[(Qdrant)]
    AG --> V[("volume: data/<br/>memory + traces")]
    AG --> L[Langfuse traces]
    LB -. "every 30 s: GET /" .-> C
    style AUTH fill:#ffe9a8,stroke:#c99a00
    style C fill:#e0e7ff,stroke:#4338ca
```

### How the image is built (layers are cached)

```mermaid
flowchart TB
    B["base: python 3.13 + uv"] --> D["uv sync (dependencies)<br/>⏱ slow, cached until uv.lock changes"]
    D --> S["COPY src, knowledge<br/>⚡ fast, rebuilt when code changes"]
    S --> U["switch to non-root user 'app'"]
    U --> R["CMD fastapi run src/api.py"]
```
Secrets are **not** in any layer: `.dockerignore` keeps `.env` out, and the keys are passed in when the container **starts**.

## 4. How the code works

### a) API-key login (`core/auth.py`)
```python
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)   # adds "Authorize" to /docs
PUBLIC_PATHS = {"/", "/ready", "/stream-demo", "/traces-ui"}

def require_api_key(request, sent = Security(api_key_header)):
    if request.url.path in PUBLIC_PATHS or not config.API_KEYS:
        return                                                         # public, or local dev
    if not any(secrets.compare_digest(sent or "", key) for key in config.API_KEYS):
        raise HTTPException(401, "Missing or wrong API key…")
```
```python
app = FastAPI(..., dependencies=[Depends(require_api_key)])         # runs before EVERY endpoint
```
- **One line protects every endpoint**, including the ones we add later.
- `AGENTIC_API_KEYS=key-for-web,key-for-mobile`: several keys, so you can **revoke one** without breaking other apps.
- **No keys set = open.** Handy on your laptop. **Never deploy without keys.**
- `secrets.compare_digest` takes the same time for any wrong key, so attackers can't guess it letter by letter.
- The rate limiter (Topic 11) now counts **per API key** (`caller_id`), and only keeps the last 6 characters of the key.
- In `/docs`, click **Authorize** and paste a key; the demo pages ask for it once and remember it in your browser.

### b) Two health checks: liveness vs readiness
| Endpoint | Question | Checks | Used by |
|---|---|---|---|
| `GET /` | "Is the process alive?" | Nothing (instant) | Docker `HEALTHCHECK`: restart if it fails |
| `GET /ready` | "Can it do real work?" | Model key set, Qdrant reachable → else **503** | Load balancers: send traffic only when ready |

Keep liveness **cheap**: if it called the model, a slow model would make the platform restart a healthy server.

### c) CORS
Browsers block a website on another domain from calling your API unless you allow it. `AGENTIC_CORS_ORIGINS=https://my-frontend.com` allows exactly that site. Empty = no other sites.

### d) The container (`Dockerfile`)
```dockerfile
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project     # exact versions from uv.lock
COPY src ./src
COPY knowledge ./knowledge
RUN useradd --create-home app && …                     # don't run as root
USER app
HEALTHCHECK … urlopen('http://127.0.0.1:8000/')
CMD ["fastapi", "run", "src/api.py", "--host", "0.0.0.0", "--port", "8000"]
```
- `--frozen`: install **exactly** what `uv.lock` says, so the server matches your laptop.
- `--no-dev`: no pytest/ruff in production.
- `fastapi run` = production mode (no reload). `--host 0.0.0.0` = accept connections from outside the container.

### e) `docker-compose.yml`
```yaml
services:
  api:
    build: .
    ports: ["8000:8000"]
    env_file: .env          # secrets at run time
    volumes: ["./data:/app/data"]   # data survives restarts
    restart: unless-stopped
```

### f) New settings (`.env`)
```
AGENTIC_API_KEYS=make-a-long-random-key,another-key-for-another-app
AGENTIC_CORS_ORIGINS=https://my-frontend.com
```
Make a strong key with: `python -c "import secrets; print(secrets.token_urlsafe(32))"`

## 5. Try it

```
docker compose up --build                 # builds the image and starts it
curl http://127.0.0.1:8000/ready          # → {"ready": true, ...}
curl http://127.0.0.1:8000/threads        # → 401 if AGENTIC_API_KEYS is set
curl -H "X-API-Key: <your key>" http://127.0.0.1:8000/threads
docker compose down                       # stop
```

## 6. Live results when built

The image was built and run with a test key:

| Check | Result |
|---|---|
| `.env` inside the image? | No ✅ (kept out by `.dockerignore`) |
| User inside the container | `app`, not root ✅ |
| `GET /` and `GET /ready` | `ok` · `ready: true` (model key set, Qdrant reachable) ✅ |
| `/threads` without / with the key | 401 / 200 ✅ |
| `/safe-agent` "cabin bag limit?" | "One bag of up to 7 kg…" ✅ (guardrails + RAG + Qdrant from inside the container) |
| `/mcp/tools` | 3 tools ✅ (the MCP server starts as a child process inside the container) |
| Docker health status | `healthy` ✅ |
| `data/` volume | `memory.sqlite` and `traces.sqlite` written to the host folder ✅ |

Image size: about 1.6 GB (LangChain, LangGraph, Qdrant client and friends). It can be made smaller with a multi-stage build, but it's fine to start.

## 7. Putting it online

Any platform that runs a container works. Typical steps are the same everywhere:

1. Push the code to GitHub (done).
2. Create a service from the repo; the platform finds the `Dockerfile`.
3. Add the **secrets** in the platform's settings: `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL`, Qdrant, Langfuse, and **`AGENTIC_API_KEYS`**.
4. Set the health check path to `/ready`, port `8000`.
5. Attach a **persistent disk** at `/app/data` (or move memory to Postgres, below).
6. Deploy → you get an `https://…` URL.

| Platform | Good for |
|---|---|
| **Render / Railway** | Easiest: connect GitHub, click deploy |
| **Fly.io** | Containers close to users, simple CLI |
| **Google Cloud Run** | Pay per request, scales to zero (but scaling to zero loses in-memory state) |
| **AWS App Runner / ECS, Azure Container Apps** | Company cloud accounts, more control |
| **Your company's Kubernetes** | Where most companies run production services; uses `/` and `/ready` as probes |

⚠️ Before going public, check with your company: the app uses the company LiteLLM proxy and your Qdrant/Langfuse accounts.

## 8. Scaling: what changes with more than one copy

We run **one worker** on purpose. Some state lives inside the process:

| State | Where now | Problem with 2+ copies | Production fix |
|---|---|---|---|
| Conversations, paused approvals | SQLite file | Each copy has its own file | **Postgres** checkpointer (`langgraph-checkpoint-postgres`) |
| Rate limits | Python memory | Each copy counts separately | **Redis**, or the LiteLLM proxy / API gateway |
| Local traces | SQLite file | Split across copies | Langfuse (already connected) |
| Vectors | Qdrant Cloud | ✅ already shared | — |

Rule of thumb: **make the app stateless** (all state in outside services), then you can run as many copies as you need.

## 9. When to use / when not

✅ Containers + API keys + health checks: for anything other people call.

⚠️ Think twice:
- **Just you, on your laptop**: `uv run fastapi dev` is simpler.
- **Long agent runs** (30 s+): some platforms cut requests at 30–60 s. Use streaming (Topic 4) or a background job queue.
- **API keys are basic auth.** For end users logging in (not apps), use real user login: OAuth / JWT, or put the API behind your company's gateway.

## 10. Production checklist

- [x] API key required (`AGENTIC_API_KEYS`) · [x] secrets only in env vars · [x] non-root container
- [x] liveness `/` and readiness `/ready` · [x] pinned versions (`uv.lock`, `--frozen`)
- [x] guardrails + rate limit (Topic 11) · [x] tracing (Topic 9) · [x] evals before each change (Topic 10)
- [ ] HTTPS (the platform usually provides it) · [ ] persistent disk or Postgres for memory
- [ ] Redis for shared rate limits when running several copies · [ ] alerts on errors, latency and cost
- [ ] run tests + cheap evals in CI (GitHub Actions) before each deploy

## 11. Check yourself

1. Why are the keys passed when the container **starts**, not copied into the image?
2. What's the difference between `/` and `/ready`, and why must `/` stay cheap?
3. Why do we copy `pyproject.toml` and `uv.lock` **before** the code in the Dockerfile?
4. What breaks if you run 3 copies of this app today, and how would you fix it?
5. Why is "no keys = open" fine on a laptop but dangerous on a server?

**My notes:**
