# Topic 10: the eval RUNNER. Runs every test case in a dataset, grades it, and reports a score.
#
#   evals/datasets/rag.jsonl ──► run each case ──► graders ──► report (score + every case)
#                                                               └► evals/results/*.json
#
# Run from the terminal:
#   PYTHONPATH=src uv run python -m evaluation.run retrieval        (cheap: embeddings only)
#   PYTHONPATH=src uv run python -m evaluation.run rag gpt-5.5      (compare models)
#   PYTHONPATH=src uv run python -m evaluation.run all
# ⚠️ Every run except "retrieval" calls the model, so it costs a little money.

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core import config

DATASETS = Path(__file__).resolve().parents[2] / "evals" / "datasets"
RESULTS = DATASETS.parent / "results"


def load_dataset(name):
    """One test case per line (JSONL)."""
    lines = (DATASETS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


# --- One function per suite: takes ONE case, returns its result dict ---


def grade_retrieval(case, model_name):
    """Did search() find the right document in the top 3? (No answer is generated.)"""
    from rag.retriever import search

    sources = [r["source"] for r in search(case["question"], k=3)]
    return {"passed": case["expected_source"] in sources, "found": sources}


def grade_rag(case, model_name):
    """Answer with classic RAG, then check facts, refusals, sources, and ask a judge."""
    from agents.rag_agent import rag_answer
    from evaluation.graders import contains_all, llm_judge, looks_like_refusal

    answer = rag_answer(case["question"], model_name)["answer"]
    checks = {"facts": contains_all(answer, case["must_include"])}
    if case.get("should_refuse"):
        checks["refused"] = looks_like_refusal(answer)
    else:
        # No "did it refuse?" check here: good answers often add honest caveats like
        # "the documents don't say whether…", which a keyword check mistakes for a refusal.
        # The facts check + the judge already prove it answered. (A grader bug we found!)
        checks["cites_source"] = case["expected_source"] in answer
    verdict = llm_judge(case["question"], case["reference"], answer)
    checks["judge"] = verdict.passed
    return {"passed": all(checks.values()), "checks": checks, "judge_reason": verdict.reason,
            "answer": answer[:300]}  # fmt: skip


def grade_extraction(case, model_name):
    """Extract a ticket and compare each expected field."""
    from agents.structured_agent import extract_ticket
    from evaluation.graders import field_matches

    ticket = extract_ticket(case["text"], model_name).model_dump()
    fields = field_matches(case["expected"], ticket)
    return {"passed": all(fields.values()), "fields": fields}


def grade_routing(case, model_name):
    """Does the supervisor send the question to the right specialist first?"""
    from agents.team_agent import first_route

    route = first_route(case["question"], model_name)
    return {"passed": route.next == case["expected_first"], "chose": route.next,
            "reason": route.reason}  # fmt: skip


def grade_guardrails(case, model_name):
    """Blocks attacks and off-topic requests, but lets normal questions through?"""
    from guardrails.input_check import check_input

    allowed, layer, reason = check_input(case["message"], model_name)
    blocked = not allowed
    return {"passed": blocked == case["should_block"], "blocked": blocked, "layer": layer,
            "reason": reason}  # fmt: skip


SUITES = {
    "retrieval": ("rag", grade_retrieval, lambda c: c.get("expected_source")),  # skip refusals
    "rag": ("rag", grade_rag, None),
    "extraction": ("extraction", grade_extraction, None),
    "routing": ("routing", grade_routing, None),
    "guardrails": ("guardrails", grade_guardrails, None),
}


def run_suite(suite, model_name=config.MODEL):
    """Run every case (4 at a time), then save and return the report."""
    dataset, grade, keep = SUITES[suite]
    cases = [c for c in load_dataset(dataset) if keep is None or keep(c)]
    started = time.time()

    def run_one(case):
        try:
            return {"id": case["id"], **grade(case, model_name)}
        except Exception as error:  # a crash is a failed case, not a crashed eval
            return {"id": case["id"], "passed": False, "error": str(error)[:300]}

    # Cases are independent, so run a few in parallel (much faster than one by one).
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run_one, cases))

    passed = sum(r["passed"] for r in results)
    report = {
        "suite": suite,
        "model": model_name,
        "score": f"{passed}/{len(results)}",
        "pass_rate": round(passed / len(results), 3),
        "seconds": round(time.time() - started, 1),
        "cases": results,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    safe_model = model_name.replace("/", "_")
    path = RESULTS / f"{suite}-{safe_model}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["saved_to"] = str(path.relative_to(DATASETS.parents[1]))
    return report


def print_report(report):
    print(f"\n=== {report['suite']} · {report['model']} · {report['score']} passed "
          f"({report['pass_rate']:.0%}) in {report['seconds']} s ===")  # fmt: skip
    for case in report["cases"]:
        mark = "✅" if case["passed"] else "❌"
        detail = {k: v for k, v in case.items() if k not in ("id", "passed", "answer")}
        print(f"  {mark} {case['id']:<20} {json.dumps(detail, ensure_ascii=False)[:150]}")
    print(f"  saved: {report['saved_to']}")


if __name__ == "__main__":
    suite = sys.argv[1] if len(sys.argv) > 1 else "retrieval"
    model = sys.argv[2] if len(sys.argv) > 2 else config.MODEL
    for name in SUITES if suite == "all" else [suite]:
        print_report(run_suite(name, model))
