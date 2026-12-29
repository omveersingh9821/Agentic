# Topic 11: put all guardrails around an agent.
#
#   user input
#     │  1. redact PII              (personal data never reaches the model or traces)
#     │  2. check input             (length → attack phrases → AI classifier)
#     ▼        blocked? → polite refusal, the agent never runs
#   AGENT (any agent: here the RAG support agent)
#     │  3. redact PII in the output (never leak personal data)
#     ▼
#   answer
#
# (Rate limiting happens even earlier, in api.py, per caller.)

from guardrails.input_check import check_input
from guardrails.pii import redact

BLOCKED_REPLY = (
    "Sorry, I can't help with that. I can answer questions about SkyNest Air policies "
    "(refunds, baggage, pets, NestPoints) and travel weather."
)


def guarded(user_input, run_agent, model_name=None):
    """Run `run_agent(clean_input)` only if the input passes every check."""
    clean_input, hidden_in = redact(user_input)

    allowed, layer, reason = check_input(clean_input, model_name)
    if not allowed:
        return {
            "blocked": True,
            "answer": BLOCKED_REPLY,
            "guardrail": {"layer": layer, "reason": reason, "pii_hidden_in_input": hidden_in},
        }

    result = run_agent(clean_input)
    clean_answer, hidden_out = redact(result["answer"])
    return {
        **result,
        "blocked": False,
        "answer": clean_answer,
        "guardrail": {
            "layer": layer,
            "reason": reason,
            "pii_hidden_in_input": hidden_in,
            "pii_hidden_in_output": hidden_out,
        },
    }
