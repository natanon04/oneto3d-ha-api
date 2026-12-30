import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from ha_api import mock_home, watcher
from ha_api.config import Settings, get_settings
from ha_api.controls import ControlError, fan_call, fan_detail, fan_online, light_call
from ha_api.fan_monitor import FanMonitor, conditions
from ha_api.main import create_app

PRINTER = mock_home.printer({"id": "p2s"})
AUTH = {"Authorization": "Bearer dev-key"}


@pytest.fixture(autouse=True)
def _mock(monkeypatch):
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    mock_home.reset()
    yield
    get_settings.cache_clear()


def test_light_and_fan_through_the_api():
    client = TestClient(create_app())
    assert client.post("/v1/printers/p2s/light", json={"on": False}).status_code == 401
    assert client.post("/v1/printers/p2s/light", json={"on": False}, headers=AUTH).status_code == 200
    assert client.get("/v1/printers/p2s", headers=AUTH).json()["light"] is False
    assert client.post("/v1/printers/p2s/fan", json={"key": "maximum_temperature", "value": 46}, headers=AUTH).status_code == 200
    settings = {item["key"]: item for item in client.get("/v1/printers/p2s/fan", headers=AUTH).json()["settings"]}
    assert settings["maximum_temperature"]["value"] == 46
    assert settings["edit_material"]["options"]


@pytest.mark.parametrize(
    ("key", "value"),
    [("factory_reset", None), ("light.kitchen", True), ("maximum_temperature", 101), ("maximum_temperature", True),
     ("fan_mode", "Turbo"), ("material_enabled", "on")],
)
def test_only_listed_settings_within_range(key, value):
    with pytest.raises(ControlError) as refused:
        fan_call(mock_home.states(), PRINTER, key, value)
    assert refused.value.status_code == 400


def test_silent_controller_takes_no_commands():
    states = mock_home.states()
    states["sensor.mock_fan_uptime"]["last_reported"] = "2020-01-01T00:00:00+00:00"
    assert not fan_online(states, "mock_fan")
    with pytest.raises(ControlError) as refused:
        fan_call(states, PRINTER, "test_fan", None)
    assert refused.value.status_code == 409
    assert fan_detail(states, "mock_fan")["online"] is False


def test_light_needs_an_entity():
    with pytest.raises(ControlError):
        light_call({"id": "x"}, True)


def test_conditions_only_while_printing():
    states = mock_home.states()
    settings = Settings()
    assert conditions(settings, states, PRINTER, "PRINTING") == {}
    states["sensor.mock_chamber_temperature"]["state"] = "55"
    states["sensor.mock_fan_rpm"]["state"] = "0"
    assert set(conditions(settings, states, PRINTER, "PRINTING")) == {"HOT", "STALLED", "BRIDGE"}
    assert conditions(settings, states, PRINTER, "IDLE") == {}
    states["sensor.mock_fan_material_type"]["state"] = "ABS"
    assert "HOT" not in conditions(settings, states, PRINTER, "PRINTING")


def test_alarm_waits_then_repeats_only_heat():
    fans = FanMonitor()
    found = {"HOT": {}, "STALLED": {}}
    fans.update("p2s", found, 60, True, now=0)
    assert fans.active("p2s") == []
    fans.update("p2s", found, 60, True, now=60)
    assert fans.active("p2s") == ["HOT", "STALLED"]
    for code, _ in fans.due("p2s", now=60):
        fans.delivered("p2s", code, now=60)
    assert fans.due("p2s", now=120) == []
    assert [code for code, _ in fans.due("p2s", now=961)] == ["HOT"]
    # A short good reading does not clear it, a lasting one does.
    fans.update("p2s", {}, 60, True, now=1000)
    fans.update("p2s", found, 60, True, now=1010)
    fans.update("p2s", {}, 60, True, now=1020)
    assert fans.active("p2s")
    fans.update("p2s", {}, 60, True, now=1080)
    assert fans.active("p2s") == []


def test_end_of_job_clears_at_once():
    fans = FanMonitor()
    fans.update("p2s", {"HOT": {}}, 0, True, now=0)
    fans.update("p2s", {}, 60, False, now=1)
    assert fans.active("p2s") == []


def test_undelivered_alert_is_tried_again(monkeypatch):
    monkeypatch.setenv("FAN_ALARM_DELAY_SECONDS", "0")
    monkeypatch.setenv("HA_PRINTERS_JSON", '[{"id":"p2s"}]')
    get_settings.cache_clear()
    mock_home.states()["sensor.mock_chamber_temperature"]["state"] = "55"
    answers = iter([False, True])
    sent = []

    async def post(_settings, printer_id, code, _detail):
        sent.append((printer_id, code))
        return next(answers) if code == "HOT" else True

    monkeypatch.setattr(watcher, "post_fan_alert", post)
    fans = FanMonitor()
    for _ in range(3):
        asyncio.run(watcher.check_fans(get_settings(), fans))
    assert sent.count(("p2s", "HOT")) == 2


def test_alert_address_sits_beside_the_printer_webhook():
    settings = Settings(ha_webhook_url="https://admin.example.test/api/webhooks/ha-printer")
    assert watcher.alert_url(settings) == "https://admin.example.test/api/webhooks/ha-alert"


@pytest.mark.parametrize(("status", "delivered"), [(200, True), (307, False), (401, False), (502, False)])
def test_alert_counts_as_delivered_only_on_success(monkeypatch, status, delivered):
    real = httpx.AsyncClient
    transport = httpx.MockTransport(lambda _: httpx.Response(status, headers={"location": "/login"}))
    monkeypatch.setattr(watcher.httpx, "AsyncClient", lambda **kwargs: real(transport=transport, **kwargs))
    settings = Settings(ha_webhook_url="https://admin.example.test/api/webhooks/ha-printer", ha_webhook_secret="s")
    assert asyncio.run(watcher.post_fan_alert(settings, "p2s", "HOT", {})) is delivered
