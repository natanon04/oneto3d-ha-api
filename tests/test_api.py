from fastapi.testclient import TestClient

from ha_api.config import get_settings
from ha_api.main import app


def test_health_is_public():
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 404


def test_printers_require_key(monkeypatch):
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    from ha_api import main

    main.settings = get_settings()
    client = TestClient(main.app)
    assert client.get("/v1/printers").status_code == 401
    listed = client.get("/v1/printers", headers={"Authorization": "Bearer dev-key"})
    assert listed.status_code == 200
    body = listed.json()["items"][0]
    assert body["id"] == "p2s"
    assert body["progress_percent"] == 62
    detail = client.get("/v1/printers/p2s", headers={"Authorization": "Bearer dev-key"})
    assert detail.status_code == 200
    missing = client.get("/v1/printers/other", headers={"Authorization": "Bearer dev-key"})
    assert missing.status_code == 404
    get_settings.cache_clear()
