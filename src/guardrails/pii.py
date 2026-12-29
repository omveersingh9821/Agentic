# Topic 11: find and hide personal data (PII = Personally Identifiable Information).
# Used twice: on the user's input (don't send it to the model or save it in traces)
# and on the agent's output (never leak someone's details).
#
#   "My card is 4111 1111 1111 1111, call 9876543210"
#   → "My card is [CARD], call [PHONE]"

import re

# Each pattern: (label, regex). Simple on purpose; real systems use libraries like Presidio.
PATTERNS = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("CARD", re.compile(r"\b\d(?:[ -]?\d){12,18}\b")),  # 13-19 digits; checked with Luhn below
    ("AADHAAR", re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b")),  # 12-digit Indian ID
    ("PHONE", re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)")),  # Indian mobile
]


def luhn_ok(number):
    """The checksum every real card number passes (filters out random long numbers)."""
    digits = [int(d) for d in number if d.isdigit()][::-1]
    total = sum(
        d if i % 2 == 0 else (d * 2 - 9 if d * 2 > 9 else d * 2) for i, d in enumerate(digits)
    )
    return len(digits) >= 13 and total % 10 == 0


def find_pii(text):
    """Every piece of personal data found, as (label, value)."""
    found = []
    for label, pattern in PATTERNS:
        for match in pattern.finditer(text or ""):
            value = match.group()
            if label == "CARD" and not luhn_ok(value):
                continue  # a long number that isn't a card (e.g. an order id)
            if any(value in v or v in value for _, v in found):
                continue  # already matched by an earlier pattern
            found.append((label, value))
    return found


def redact(text):
    """Replace personal data with [LABEL]. Returns (clean text, list of labels hidden)."""
    labels = []
    for label, value in find_pii(text):
        text = text.replace(value, f"[{label}]")
        labels.append(label)
    return text, labels
