from agents.graph_agent import draw_graph


# Checks the graph's shape without calling any model.
def test_graph_has_model_and_tools_nodes():
    diagram = draw_graph()
    assert "model" in diagram
    assert "tools" in diagram
