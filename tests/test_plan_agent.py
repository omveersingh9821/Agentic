from agents.plan_agent import draw_graph, next_step


# The routing rule, tested on its own (no model needed).
def test_more_steps_left_goes_to_executor():
    state = {"plan": ["a", "b"], "results": [{"step": "a", "result": "ok"}]}
    assert next_step(state) == "executor"


def test_all_steps_done_goes_to_finalizer():
    state = {"plan": ["a"], "results": [{"step": "a", "result": "ok"}]}
    assert next_step(state) == "finalizer"


def test_empty_plan_goes_straight_to_finalizer():
    assert next_step({"plan": [], "results": []}) == "finalizer"


def test_graph_has_three_nodes():
    diagram = draw_graph()
    for node in ["planner", "executor", "finalizer"]:
        assert node in diagram
