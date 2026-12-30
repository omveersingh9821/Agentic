from fastapi.testclient import TestClient

from api import app
from core import config
from core.auth import caller_id

client = TestClient(app)


def test_no_keys_configured_means_open(monkeypatch):
    monkeypatch.setattr(config, "API_KEYS", [])
    assert client.get("/threads").status_code == 200


def test_keys_configured_require_the_header(monkeypatch):
    monkeypatch.setattr(config, "API_KEYS", ["key-one", "key-two"])
    assert client.get("/threads").status_code == 401  # no key
    assert client.get("/threads", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/threads", headers={"X-API-Key": "key-two"}).status_code == 200


def test_health_and_demo_pages_stay_public(monkeypatch):
    monkeypatch.setattr(config, "API_KEYS", ["secret"])
    assert client.get("/").status_code == 200
    assert client.get("/stream-demo").status_code == 200
    assert client.get("/docs").status_code == 200


def test_ready_reports_checks():
    data = client.get("/ready").json()  # tests use an in-memory Qdrant, so it is reachable
    checks = data["checks"] if "checks" in data else data["detail"]["checks"]  # 200 or 503
    assert checks["vector_db"] is True


def test_caller_id_never_keeps_the_whole_key():
    class FakeRequest:
        headers = {"x-api-key": "super-secret-key-123456"}
        client = None

    assert caller_id(FakeRequest()) == "key:123456"
