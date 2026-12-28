from fastapi.testclient import TestClient

from ha_api.config import get_settings
from ha_api.gotenberg import MOCK_PDF
from ha_api.main import create_app


def test_html_to_pdf_mock(monkeypatch):
    monkeypatch.setenv("PDF_RENDER_SECRET", "pdf-secret")
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    client = TestClient(create_app())
    missing = client.post("/v1/html-to-pdf", json={"html": "<html></html>", "paper_width_mm": 148, "paper_height_mm": 210})
    assert missing.status_code == 401
    with_print_key = client.post(
        "/v1/html-to-pdf",
        headers={"Authorization": "Bearer dev-key"},
        json={"html": "<html></html>", "paper_width_mm": 148, "paper_height_mm": 210},
    )
    assert with_print_key.status_code == 401
    rendered = client.post(
        "/v1/html-to-pdf",
        headers={"Authorization": "Bearer pdf-secret"},
        json={"html": "<html><body>hi</body></html>", "paper_width_mm": 148, "paper_height_mm": 210},
    )
    assert rendered.status_code == 200
    assert rendered.headers["content-type"].startswith("application/pdf")
    assert rendered.content == MOCK_PDF
    get_settings.cache_clear()


def test_html_to_pdf_secret_not_configured(monkeypatch):
    monkeypatch.setenv("HA_MODE", "mock")
    monkeypatch.delenv("PDF_RENDER_SECRET", raising=False)
    get_settings.cache_clear()
    client = TestClient(create_app())
    res = client.post(
        "/v1/html-to-pdf",
        headers={"Authorization": "Bearer anything"},
        json={"html": "<html></html>", "paper_width_mm": 210, "paper_height_mm": 297},
    )
    assert res.status_code == 503
    get_settings.cache_clear()


def test_html_to_pdf_rejects_print_key_on_cups_route_inverse(monkeypatch):
    monkeypatch.setenv("PDF_RENDER_SECRET", "pdf-secret")
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    client = TestClient(create_app())
    listed = client.get("/v1/printers", headers={"Authorization": "Bearer pdf-secret"})
    assert listed.status_code == 401
    get_settings.cache_clear()
