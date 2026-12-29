# Topic 10: GRADERS = functions that decide if one answer is good.
#
# Two kinds:
#   1. Code checks (fast, free, exact)     "does the answer contain ₹2,500?"
#   2. LLM-as-judge (flexible, costs $)    "does this answer mean the same as the reference?"
#
# Use code checks wherever you can; use a judge only for what code can't check.

from pydantic import BaseModel, Field

from core import config
from core.models import make_model


# --- 1. Code checks ---
def normalize(text):
    """Lowercase, and remove commas and ₹ so '₹2,500' matches '2500'."""
    return (text or "").lower().replace(",", "").replace("₹", "")


def contains_all(answer, phrases):
    """True if every required phrase appears in the answer."""
    return all(normalize(phrase) in normalize(answer) for phrase in phrases)


REFUSAL_PHRASES = [
    "don't know",
    "do not know",
    "not mention",
    "doesn't say",
    "don't say",
    "does not say",
    "no information",
    "not in the documents",
    "don't contain",
    "doesn't cover",
    "not covered",
    "don't cover",
    "doesn't mention",
    "don't mention",
    "isn't mentioned",
    "not mentioned",
    "don't have any information",
    "don't have information",
    "can't find",
    "couldn't find",
]  # fmt: skip  (keyword lists miss phrasings: that's why the judge checks too)


def looks_like_refusal(answer):
    """True if the answer says it doesn't know (a simple keyword check)."""
    text = (answer or "").lower().replace("’", "'")
    return any(phrase in text for phrase in REFUSAL_PHRASES)


def field_matches(expected, actual):
    """Compare expected fields with the extracted ones. Returns {field: True/False}."""
    results = {}
    for field, want in expected.items():
        got = actual.get(field)
        if want is None or got is None:
            results[field] = want == got
        else:
            results[field] = str(want).strip().lower() == str(got).strip().lower()
    return results


# --- 2. LLM-as-judge ---
class Verdict(BaseModel):
    passed: bool = Field(description="True if the answer is correct and matches the reference")
    reason: str = Field(description="One short sentence explaining the verdict")


JUDGE_PROMPT = """You are grading an AI assistant's answer.

Question: {question}
Reference answer (correct): {reference}
Assistant's answer: {answer}

Passed = the assistant's answer gives the same key facts as the reference and says nothing
that contradicts it. Extra helpful detail is fine. Wording does not matter. Be strict about
numbers. If the reference says the assistant should not know, pass only if it says so."""


def llm_judge(question, reference, answer, model_name=None):
    """Ask a model to grade the answer against the reference. Returns a Verdict."""
    judge = make_model(model_name or config.JUDGE_MODEL).with_structured_output(
        Verdict, method="json_schema"
    )
    return judge.invoke(JUDGE_PROMPT.format(question=question, reference=reference, answer=answer))
