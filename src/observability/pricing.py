# Topic 9: what each model costs, in US dollars per 1 million tokens (input, output).
# Claude prices are Anthropic's list prices. Add other models when you know their price;
# unknown models show cost = None instead of a made-up number.
# (Your company's proxy may bill differently. Treat these as estimates.)

PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def estimate_cost(model, input_tokens, output_tokens):
    """Dollar cost of one model call, or None if we don't know the model's price."""
    for name, (input_price, output_price) in PRICES.items():
        if model and name in model:  # matches "claude-opus-5-5" and "anthropic/claude-opus-5-5"
            return (input_tokens * input_price + output_tokens * output_price) / 1_000_000
    return None
