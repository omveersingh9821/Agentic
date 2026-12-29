from evaluation.graders import contains_all, field_matches, looks_like_refusal
from evaluation.run import SUITES, load_dataset


# The graders are code, so they need tests too ("grade the grader").
def test_contains_all_ignores_commas_and_rupee_sign():
    assert contains_all("It costs ₹2,500 per flight.", ["2500"])
    assert not contains_all("It costs ₹2,000.", ["2,500"])


def test_refusal_detection():
    assert looks_like_refusal("I don't know. The documents don't mention meals.")
    assert looks_like_refusal("I don’t have any information about meals.")  # curly apostrophe
    assert not looks_like_refusal("The cabin bag limit is 7 kg.")


def test_field_matches_is_case_insensitive_and_checks_nulls():
    expected = {"category": "refund", "email": None}
    assert field_matches(expected, {"category": "Refund", "email": None}) == {
        "category": True,
        "email": True,
    }
    assert field_matches(expected, {"category": "refund", "email": "made@up.com"})["email"] is False


# The datasets must be valid, or every eval run breaks.
def test_every_dataset_loads_and_has_ids():
    for dataset in {d for d, _, _ in SUITES.values()}:
        cases = load_dataset(dataset)
        assert cases
        ids = [c["id"] for c in cases]
        assert len(ids) == len(set(ids))  # no duplicate ids


def test_rag_cases_have_what_the_grader_needs():
    for case in load_dataset("rag"):
        assert {"question", "reference", "must_include"} <= case.keys()
        assert case.get("should_refuse") or case["expected_source"]
