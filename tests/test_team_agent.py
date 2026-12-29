import pytest
from pydantic import ValidationError

from agents.team_agent import MAX_TURNS, choose_next, draw_graph, format_notes
from schemas.outputs import Route


# Routing rules, tested without any model.
def test_supervisor_choice_is_followed():
    assert choose_next("policy_expert", turns_done=0) == "policy_expert"


def test_finish_goes_to_writer():
    assert choose_next("FINISH", turns_done=1) == "writer"


def test_turn_limit_forces_writer():
    assert choose_next("weather_expert", turns_done=MAX_TURNS) == "writer"


def test_route_only_allows_known_specialists():
    with pytest.raises(ValidationError):
        Route(next="pizza_expert", task="x", reason="y")


def test_notes_are_formatted_for_the_supervisor():
    notes = [{"agent": "weather_expert", "task": "Delhi weather", "result": "32°C"}]
    assert format_notes(notes) == "- weather_expert (Delhi weather): 32°C"
    assert format_notes([]) == "(none yet)"


def test_graph_has_all_team_members():
    diagram = draw_graph()
    for node in ["supervisor", "policy_expert", "weather_expert", "writer"]:
        assert node in diagram
