# Topic 10 — Evals (automatic testing for AI)

**Code:** `src/evaluation/graders.py` (how to score), `src/evaluation/run.py` (runner) · **Data:** `evals/datasets/*.jsonl` · **Endpoints:** `GET /evals/suites`, `POST /evals/run` · **Tests:** `tests/test_evals.py`

## 1. What is it?

Normal tests check code: `add(2, 3) == 5`, always. AI answers are **different every time** and can be right in many wordings, so normal tests don't work. Without something better, people "test" by trying 3 questions and saying *"looks good"*. That's a **vibe check**.

An **eval** is a fixed set of test cases + a way to **score** each answer + a **number** at the end:

```
11 questions with known correct answers  →  run the agent  →  grade each answer  →  "11/11 passed (100%)"
```

Change a prompt, a model, a chunk size or a tool, run the eval again, and **compare the numbers**.

## 2. Why do we need it?

| Without evals | With evals |
|---|---|
| "The new prompt feels better" | "The new prompt: 11/11 → 1/11. Revert it." |
| "Should we switch to GPT? It's cheaper." | "GPT scores the same on our 32 cases: safe to try." |
| A fix for one question silently breaks five others | The eval shows every case, every time |
| Fear of changing anything | Change freely, the eval catches regressions |

Evals are to AI what unit tests are to code. Teams that ship good agents spend a lot of their time on evals.

## 3. Visualize it

### The eval loop

```mermaid
flowchart LR
    D[(evals/datasets<br/>rag · extraction · routing)] --> R[runner<br/>4 cases in parallel]
    R --> A[agent under test<br/>model X, prompt Y]
    A --> G{graders}
    G -- "code checks<br/>(facts, sources, fields)" --> S
    G -- "LLM judge<br/>(same meaning as reference?)" --> S
    S[score + every case] --> F[(evals/results/*.json)]
    S --> H{better or<br/>worse?}
    H -- "change prompt / model / chunks" --> A
    style D fill:#e0e7ff,stroke:#4338ca
    style G fill:#ffe9a8,stroke:#c99a00
```

### What each suite tests

```mermaid
flowchart TB
    subgraph RT["retrieval (no model, ~free)"]
        r1[question] --> r2[search top 3] --> r3{right file found?}
    end
    subgraph RG["rag (Topic 6)"]
        g1[question] --> g2[answer] --> g3{facts? source? refusal? judge?}
    end
    subgraph EX["extraction (Topic 3)"]
        e1[message] --> e2[SupportTicket] --> e3{each field correct?}
    end
    subgraph RO["routing (Topic 7)"]
        o1[question] --> o2[supervisor's 1st choice] --> o3{right specialist?}
    end
```

Each suite tests **one part** of the system. When the RAG score drops, run `retrieval` too: if retrieval is still 9/9, the problem is the answer step, not the search.

## 4. The test cases (datasets)

One JSON object per line (`.jsonl`). Adding a test = adding a line.

```json
{"id": "pet-fee", "question": "How much does it cost to bring my cat in the cabin?",
 "expected_source": "baggage.md", "must_include": ["2,500"],
 "reference": "₹2,500 per flight, if cat plus carrier weigh 8 kg or less."}
{"id": "meals-unknown", "question": "Does SkyNest serve vegetarian meals?",
 "expected_source": null, "should_refuse": true, "must_include": [],
 "reference": "The documents don't say. The assistant should say it doesn't know."}
```

Good datasets include:
- **Normal cases**: the questions users really ask.
- **Edge cases**: tricky ones (a 9 kg dog when the limit is 8 kg).
- **Negative cases**: things it *should not* answer (meals, WiFi): this tests "no hallucination".
- **Real failures**: every bug a user reports becomes a new case, so it never comes back. Traces (Topic 9) are the best source.

## 5. The graders: how answers are scored

### a) Code checks: fast, free, exact (use first)
```python
contains_all(answer, ["2,500"])           # required facts present? (ignores commas and ₹)
case["expected_source"] in answer          # cites the right file?
looks_like_refusal(answer)                 # says "I don't know" when it should?
field_matches(expected, ticket)            # extraction: each field equal?
route.next == case["expected_first"]       # routing: right specialist?
```

### b) LLM-as-judge: for what code can't check
```python
class Verdict(BaseModel):
    passed: bool
    reason: str

judge.invoke("Question… Reference… Assistant's answer… Passed = same key facts, no contradiction")
```
A model compares the answer with the **reference answer** and returns structured output (Topic 3). Tips:
- Give the judge a **reference** answer. Judging "is this good?" without one is much less reliable.
- Ask for **pass/fail + a reason**, not a 1–10 score. Binary verdicts are more consistent, and the reason helps you debug.
- The judge is configurable: `AGENTIC_JUDGE_MODEL` in `.env`.

### c) Combine: a case passes only if **every** check passes

## 6. Live results when built

| Suite | Claude Opus 5.5 | GPT-5.5 | Time |
|---|---|---|---|
| retrieval | 9/9 | (no model) | ~5 s |
| rag | 11/11 *(after fixing our grader)* | 11/11 | ~19 s |
| extraction | 5/5 | 5/5 | ~5 s |
| routing | 5/5 | 5/5 | ~4 s |

### Two lessons we learned while building it

**1. Graders have bugs too.** The first Claude RAG run scored **8/11**. All 3 failures were on one check, while the judge said "passed". The answers were correct, with honest extras like *"The documents don't say whether Gold members also get priority check-in."* My keyword check saw "don't say" and called it a refusal. **Always read the failures before believing the score.** We removed that check (facts + judge already prove it answered), and added unit tests for the graders.

**2. Evals catch regressions you wouldn't notice.** We swapped the RAG rules for a "bad" prompt (*"Answer confidently"*, no rules). Answers still *looked* fine to a human. The eval dropped from **11/11 to 1/11**: no answer cited its source any more. A vibe check would have shipped it.

## 7. Try it

Terminal:
```
PYTHONPATH=src uv run python -m evaluation.run retrieval          # cheap
PYTHONPATH=src uv run python -m evaluation.run rag                # Claude
PYTHONPATH=src uv run python -m evaluation.run rag gpt-5.5        # compare models
PYTHONPATH=src uv run python -m evaluation.run all
```
API: `POST /evals/run` → `{"suite": "routing", "model": "gpt-5.5"}`.

Every run is saved in `evals/results/` (git-ignored), so you can compare runs over time.

Exercise: add a question to `evals/datasets/rag.jsonl` that the agent gets **wrong**, then try to fix the prompt or chunking until it passes, without breaking the others.

## 8. When to use / when not

✅ Always, as soon as an agent matters:
- **Before changing** a prompt, model, retrieval setting or tool.
- **Before switching models** (cheaper/newer): same eval, compare.
- In **CI**: run the cheap suites on every pull request, the full set nightly.

⚠️ Watch out for:
- **Cost**: every case calls the model (plus the judge). Our full run is a few cents; big datasets aren't. Run `retrieval`-style cheap suites often, expensive ones less often.
- **Too few cases**: 11 cases means one failure = 9%. Grow to 50–200 real cases over time.
- **Overfitting**: tuning prompts until *these* cases pass. Keep some cases you never tune on.
- **Trusting the judge blindly**: spot-check its verdicts, like we did.
- **Non-determinism**: the same run can vary. For important decisions run twice, or use more cases.

## 9. Kinds of evals

| Kind | Checks | Example here |
|---|---|---|
| **Component** | One part alone | retrieval, routing, extraction |
| **End-to-end** | The full answer | rag |
| **Trajectory** | The *steps* the agent took (right tools, no wasted calls) | Could use our traces (Topic 9) |
| **Online** | Real traffic in production: thumbs up/down, judge on a sample | Langfuse scores |
| **Safety / red-team** | Prompt injection, harmful requests | Topic 11 |

## 10. Alternatives (tools)

| Tool | What |
|---|---|
| **Our runner** | ~130 lines, learn how it works |
| **pytest** | Run evals as tests in CI (with thresholds, e.g. "≥ 90%") |
| **Langfuse** | Datasets, experiments and scores, next to your traces (already connected!) |
| **LangSmith** | Datasets + evaluators + comparisons |
| **promptfoo** | YAML-based evals from the command line, great for prompt comparisons |
| **Ragas / DeepEval** | Ready-made RAG metrics (faithfulness, context precision…) |
| **Inspect** | An open-source eval framework for LLM tasks |

## 11. Check yourself

1. Why can't a normal `assert answer == "..."` test an AI answer?
2. When should you use a code check, and when an LLM judge?
3. Our first run said 8/11. Why was the agent not actually wrong?
4. The RAG score drops but retrieval is still 9/9. Where is the problem?
5. Why do the "meals" and "WiFi" cases matter even though they have no answer?

**My notes:**
