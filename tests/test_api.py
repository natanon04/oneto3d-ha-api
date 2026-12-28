from fastapi.testclient import TestClient

from ha_api.config import get_settings
from ha_api.main import create_app


def test_health_is_public(monkeypatch):
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    client = TestClient(create_app())
    body = client.get("/health").json()
    assert body == {"status": "ok", "pdf": {"ready": True, "engine": "mock"}}
    assert client.get("/docs").status_code == 404
    get_settings.cache_clear()


def test_printers_require_key(monkeypatch):
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    client = TestClient(create_app())
    assert client.get("/v1/printers").status_code == 401
    listed = client.get("/v1/printers", headers={"Authorization": "Bearer dev-key"})
    assert listed.status_code == 200
    body = listed.json()["items"][0]
    assert body["id"] == "p2s"
    assert body["progress_percent"] == 62
    assert body["task_name"] == "quote-job"
    detail = client.get("/v1/printers/p2s", headers={"Authorization": "Bearer dev-key"})
    assert detail.status_code == 200
    missing = client.get("/v1/printers/other", headers={"Authorization": "Bearer dev-key"})
    assert missing.status_code == 404
    get_settings.cache_clear()


def test_docs_when_enabled(monkeypatch):
    monkeypatch.setenv("HA_ENABLE_DOCS", "true")
    get_settings.cache_clear()
    client = TestClient(create_app())
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    get_settings.cache_clear()
