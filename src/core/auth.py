# Topic 12: API-key login. Every request must send a valid key in the X-API-Key header.
#
#   request ──► public path? ("/", "/ready", demo pages) ──► allowed
#           ──► no API_KEYS set (local dev)?             ──► allowed
#           ──► X-API-Key header matches a key?          ──► allowed
#           ──► otherwise                                ──► 401 Unauthorized

import secrets

from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

from core import config

# Anyone may open these: health checks (for the hosting platform) and the demo pages
# (just HTML; the API calls they make still need a key).
# Declaring the header this way adds an "Authorize" button to /docs.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

PUBLIC_PATHS = {"/", "/ready", "/stream-demo", "/traces-ui"}


def require_api_key(request: Request, sent: str | None = Security(api_key_header)):
    """Runs before every endpoint (added to the app in api.py)."""
    if request.url.path in PUBLIC_PATHS or not config.API_KEYS:
        return
    sent = sent or ""
    # compare_digest takes the same time whether the key is almost right or totally wrong,
    # so an attacker can't guess it letter by letter by timing the answers.
    if not any(secrets.compare_digest(sent, key) for key in config.API_KEYS):
        raise HTTPException(401, "Missing or wrong API key. Send it in the X-API-Key header.")


def caller_id(request: Request):
    """Who is calling: their API key if they sent one, else their IP. Used for rate limits."""
    key = request.headers.get("x-api-key")
    if key:
        return "key:" + key[-6:]  # never store or log the whole key
    return request.client.host if request.client else "unknown"
