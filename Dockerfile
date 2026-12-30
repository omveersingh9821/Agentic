# Topic 12: package the app as a container image: the same box runs on any laptop or server.
#
# Build:  docker build -t agentic .
# Run:    docker run --env-file .env -p 8000:8000 -v "$PWD/data:/app/data" agentic
# (or simply: docker compose up --build)

# Start from an image that already has Python 3.13 and uv.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# 1. Install dependencies first. Docker caches each step, so as long as pyproject.toml and
#    uv.lock don't change, this slow step is skipped on the next build (code changes only).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. Then copy our code and the documents for RAG.
COPY src ./src
COPY knowledge ./knowledge

# 3. Don't run as root: if someone breaks in through the app, they get few permissions.
RUN useradd --create-home app && mkdir -p data && chown -R app:app /app
USER app

# Use the virtual environment uv made, without typing "uv run" each time.
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# Docker asks every 30 s "are you alive?" (the cheap / endpoint).
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/')" || exit 1

# "fastapi run" = production mode: no auto-reload, listens on all network interfaces.
# One worker on purpose: rate limits and paused approvals live in this process (see the doc).
CMD ["fastapi", "run", "src/api.py", "--host", "0.0.0.0", "--port", "8000"]
