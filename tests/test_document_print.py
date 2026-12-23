import base64
import struct

from fastapi.testclient import TestClient

from ha_api.config import get_settings
from ha_api.cups import encode_print_job, parse_cups_job_id
from ha_api.main import create_app

PDF = b"%PDF-1.4 test\n%%EOF\n"


def test_ipp_round_trip_job_id():
    payload = encode_print_job(
        printer_uri="ipp://labelprint.local:631/printers/FlashLabel_Y486BT",
        pdf=PDF,
        title="label-test",
        media="Custom.100x150mm",
        request_id=9,
    )
    assert payload.startswith(b"\x01\x01")
    assert PDF in payload
    response = bytearray(struct.pack(">BBHI", 1, 1, 0x0000, 9))
    response.append(0x02)
    response += struct.pack(">BH", 0x21, 6) + b"job-id" + struct.pack(">H", 4) + struct.pack(">i", 11)
    response.append(0x03)
    assert parse_cups_job_id(bytes(response), "fallback") == "11"


def test_document_print_mock(monkeypatch):
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    client = TestClient(create_app())
    missing = client.post("/v1/document-prints", json={})
    assert missing.status_code == 401
    body = {
        "job_id": "job-1",
        "queue": "FlashLabel_Y486BT",
        "pdf_base64": base64.b64encode(PDF).decode(),
        "media": "Custom.100x150mm",
        "title": "test-label",
    }
    printed = client.post(
        "/v1/document-prints",
        headers={"Authorization": "Bearer dev-key"},
        json=body,
    )
    assert printed.status_code == 200
    assert printed.json() == {
        "cups_job_id": "FlashLabel_Y486BT-mock",
        "queue": "FlashLabel_Y486BT",
        "job_id": "job-1",
    }
    denied = client.post(
        "/v1/document-prints",
        headers={"Authorization": "Bearer dev-key"},
        json={**body, "queue": "Office_Printer"},
    )
    assert denied.status_code == 400
    get_settings.cache_clear()


def test_document_print_rejects_non_pdf(monkeypatch):
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    client = TestClient(create_app())
    res = client.post(
        "/v1/document-prints",
        headers={"Authorization": "Bearer dev-key"},
        json={
            "job_id": "job-1",
            "queue": "Canon_E4570_A5",
            "pdf_base64": base64.b64encode(b"not-a-pdf").decode(),
        },
    )
    assert res.status_code == 400
    get_settings.cache_clear()
