# One place that knows how to talk to every provider.
# All models go through the same LiteLLM proxy; only the request format differs.

from langchain.chat_models import init_chat_model
from openai import OpenAI

from core import config

TIMEOUT_SECONDS = 60  # give up on a slow provider after this long


def get_format(model_name):
    """Claude uses the Anthropic format. Every other provider uses the OpenAI format."""
    if "claude" in model_name.lower():
        return "anthropic"
    return "openai"


def make_model(model_name):
    """Build a LangChain chat model for any provider."""
    if get_format(model_name) == "anthropic":
        return init_chat_model(
            model_name,
            model_provider="anthropic",
            base_url=config.BASE_URL,
            api_key=config.API_KEY,
            max_tokens=config.MAX_TOKENS,
            timeout=TIMEOUT_SECONDS,
        )
    return init_chat_model(
        model_name,
        model_provider="openai",
        base_url=f"{config.BASE_URL}/v1",
        api_key=config.API_KEY,
        timeout=TIMEOUT_SECONDS,
    )


def list_models():
    """Ask the proxy which models it offers."""
    client = OpenAI(base_url=f"{config.BASE_URL}/v1", api_key=config.API_KEY)
    return [model.id for model in client.models.list()]


def get_backup_models(model_name):
    """Backup models to try if the main one fails (never the main one itself)."""
    return [name for name in config.FALLBACK_MODELS if name != model_name]


def make_embeddings():
    """Embedding model (text → list of numbers), through the proxy in OpenAI format."""
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=config.EMBEDDING_MODEL,
        base_url=f"{config.BASE_URL}/v1",
        api_key=config.API_KEY,
    )
