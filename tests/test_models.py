from core import config
from core.models import get_backup_models, get_format


def test_claude_uses_anthropic_format():
    assert get_format("claude-opus-5-5") == "anthropic"
    assert get_format("anthropic/claude-sonnet-4-6") == "anthropic"


def test_other_providers_use_openai_format():
    assert get_format("gpt-5.5") == "openai"
    assert get_format("gemini/gemini-3.1-flash-lite-preview") == "openai"


def test_backups_never_include_main_model():
    main = config.FALLBACK_MODELS[0]
    assert main not in get_backup_models(main)
