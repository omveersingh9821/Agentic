# Talking to the model. Every model call in the project goes through this file.

import anthropic

from core import config

# The client finds ANTHROPIC_API_KEY and ANTHROPIC_BASE_URL in the environment by itself.
client = anthropic.Anthropic()


def get_text(response):
    """The reply is a list of "blocks". Join the text blocks into one string."""
    answer = ""
    for block in response.content:
        if block.type == "text":
            answer += block.text
    return answer


def ask(question):
    """Send one question to the model and return its answer as text."""
    response = client.messages.create(
        model=config.MODEL,
        max_tokens=config.MAX_TOKENS,
        messages=[{"role": "user", "content": question}],
    )
    return get_text(response)
