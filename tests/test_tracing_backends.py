from observability import backends
from observability.backends import TraceSession


def test_local_backend_returns_a_summary():
    session = TraceSession(["local"], "test", "hi")
    assert len(session.callbacks) == 1
    assert session.end(output="ok")["name"] == "test"


def test_no_backends_means_no_callbacks():
    session = TraceSession([], "test", "hi")
    assert session.callbacks == []
    assert session.end() is None


def test_unknown_backend_is_skipped_not_a_crash():
    session = TraceSession(["local", "made-up-tool"], "test", "hi")
    assert len(session.callbacks) == 1


def test_a_broken_backend_never_breaks_the_agent(monkeypatch):
    class Broken:
        def start(self, name, user_input):
            raise RuntimeError("tracing service is down")

    monkeypatch.setitem(backends.BACKENDS, "broken", Broken)
    session = TraceSession(["broken", "local"], "test", "hi")
    assert len(session.callbacks) == 1  # only local started
    assert session.end()["name"] == "test"
