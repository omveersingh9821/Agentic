from agents.hitl_agent import draw_graph, is_waiting
from tools.langchain_tools import RISKY_TOOLS, send_email


# These check the setup without calling any model.
def test_graph_has_approval_step():
    assert "approval" in draw_graph()


def test_send_email_is_risky():
    assert "send_email" in RISKY_TOOLS


def test_send_email_is_fake():
    assert "Pretend" in send_email.invoke({"to": "a@b.com", "subject": "Hi", "body": "Hello"})


def test_unknown_thread_is_not_waiting():
    assert is_waiting("no-such-thread") is False
