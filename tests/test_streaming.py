from fastapi.testclient import TestClient

import api

client = TestClient(api.app)


def test_sse_format():
    lines = list(api.to_sse([{"type": "token", "text": "Hi"}]))
    assert lines == ['data: {"type": "token", "text": "Hi"}\n\n']


def test_stream_endpoint_sends_events(monkeypatch):
    # Replace the real model call with a fake stream, so no model is called.
    def fake_stream(question):
        yield {"type": "token", "text": "Hel"}
        yield {"type": "token", "text": "lo"}
        yield {"type": "done"}

    monkeypatch.setattr(api, "stream_answer", fake_stream)
    response = client.post("/stream/ask", json={"question": "hi"})

    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.count("data: ") == 3
    assert '"text": "lo"' in response.text


def test_demo_page_is_served():
    assert "Streaming agent" in client.get("/stream-demo").text
