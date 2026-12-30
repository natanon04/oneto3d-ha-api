import asyncio
import json
import stat

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from websockets.asyncio.server import unix_serve

from ha_api import live as module
from ha_api.config import Settings, get_settings
from ha_api.live import LiveError, LiveVideo, allowed_message, direct_viewers, live_sources
from ha_api.main import create_app

COLA = '[{"id":"cola","host":"192.168.1.9","access_code":"se/cret"}]'
KEY = {"Authorization": "Bearer dev-key"}


def video(**options) -> LiveVideo:
    return LiveVideo(Settings(live_sources_json=COLA, **options))


def watched_by(count):
    async def viewers(_):
        return count

    return viewers


def test_the_printer_address_is_built_from_host_and_code():
    assert live_sources(Settings(live_sources_json=COLA)) == {"cola": "rtspx://bblp:se%2Fcret@192.168.1.9:322/streaming/live/1"}
    assert live_sources(Settings(live_sources_json="")) == {}


@pytest.mark.parametrize("value", [
    '[{"id":"a","host":"1.2.3.4","access_code":"hidden-code"',
    '[{"id":"a","access_code":"hidden-code"}]',
    '[{"id":"a","host":"1.2.3.4/x","access_code":"hidden-code"}]',
    '[{"id":"a","url":"exec:hidden-code"}]',
    '{"id":"hidden-code"}',
])
def test_a_wrong_setting_turns_video_off_without_logging_it(value, caplog):
    assert live_sources(Settings(live_sources_json=value)) == {}
    assert "live video is off" in caplog.text
    assert "hidden-code" not in caplog.text


def test_only_viewing_messages_pass():
    offer = json.dumps({"type": "webrtc/offer", "value": "v=0"})
    assert json.loads(allowed_message(offer, True)) == {"type": "webrtc/offer", "value": "v=0"}
    mse = json.dumps({"type": "mse", "value": "avc1.640029"})
    assert allowed_message(mse, True)
    assert allowed_message(mse, False) is None
    # This form can name other servers for go2rtc to contact.
    assert allowed_message(json.dumps({"type": "webrtc", "value": {"sdp": "v=0", "ice_servers": []}}), True) is None
    for text in ('{"type":"hls"}', "[]", "nope", '{"type":"mse","value":{}}', json.dumps({"type": "mse", "value": "x" * 70_000})):
        assert allowed_message(text, True) is None


def test_a_ticket_works_once_and_only_for_a_minute(monkeypatch):
    monkeypatch.setattr(LiveVideo, "_viewers", watched_by(0))
    clock = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    player = video()
    ticket = asyncio.run(player.issue_ticket("cola"))
    assert player.use_ticket(ticket) == "cola"
    assert player.use_ticket(ticket) is None
    late = asyncio.run(player.issue_ticket("cola"))
    clock[0] += 61
    assert player.use_ticket(late) is None
    assert player.use_ticket("made-up") is None


def test_no_ticket_for_an_unknown_printer_or_a_full_house(monkeypatch):
    monkeypatch.setattr(LiveVideo, "_viewers", watched_by(3))
    with pytest.raises(LiveError) as unknown:
        asyncio.run(video().issue_ticket("other"))
    with pytest.raises(LiveError) as full:
        asyncio.run(video().issue_ticket("cola"))
    assert (unknown.value.status_code, full.value.status_code) == (404, 429)


def test_a_blocked_direct_connection_takes_no_seat():
    streams = {
        "cola": {"consumers": [
            {"user_agent": "viewer-a", "bytes_send": 1000},
            {"user_agent": "viewer-b", "senders": [{"bytes": 500}]},
            {"user_agent": "something else", "bytes_send": 9},
        ]},
        "other": {"consumers": None},
        "idle": None,
    }
    assert direct_viewers(streams) == {"viewer-a"}


def test_go2rtc_is_started_again_and_its_config_is_private(tmp_path, monkeypatch):
    log = tmp_path / "starts"
    binary = tmp_path / "go2rtc"
    binary.write_text(f"#!/bin/sh\necho start >> {log}\nexit 1\n")
    binary.chmod(0o755)

    real_sleep = asyncio.sleep
    monkeypatch.setattr(module.asyncio, "sleep", lambda _: real_sleep(0.01))

    async def run():
        player = video(go2rtc_binary=str(binary))
        await player.start()
        config = player._folder / "go2rtc.yaml"
        mode = stat.S_IMODE(config.stat().st_mode)
        settings = json.loads(config.read_text())
        for _ in range(200):
            if log.exists() and log.read_text().count("start") >= 3:
                break
            await real_sleep(0.02)
        await player.stop()
        return mode, settings, config.exists()

    mode, settings, left = asyncio.run(run())
    assert log.read_text().count("start") >= 3
    assert mode == 0o600 and not left
    assert settings["api"]["listen"] == "" and settings["rtsp"]["listen"] == ""


def test_live_routes(monkeypatch):
    seen = []

    async def go2rtc(connection):
        seen.append((connection.request.path, connection.request.headers["user-agent"][:7]))
        async for text in connection:
            seen.append(json.loads(text)["type"])
            await connection.send(json.dumps({"type": "mse", "value": "video/mp4"}))
            await connection.send(b"picture")

    async def start(self):
        self._folder = module.Path(module.tempfile.mkdtemp(prefix="live-"))
        self.server = await unix_serve(go2rtc, self._socket)

    monkeypatch.setattr(LiveVideo, "start", start)
    monkeypatch.setattr(LiveVideo, "_viewers", watched_by(0))
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    monkeypatch.setenv("LIVE_SOURCES_JSON", COLA)
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        assert client.post("/v1/printers/cola/live").status_code == 401
        assert client.post("/v1/printers/other/live", headers=KEY).status_code == 404
        answer = client.post("/v1/printers/cola/live", headers=KEY)
        assert "se/cret" not in answer.text and "192.168" not in answer.text
        ticket = answer.json()["ticket"]

        for first in ({"type": "ticket", "value": "made-up"}, {"type": "mse", "value": ""}):
            with client.websocket_connect("/v1/live") as browser:
                browser.send_json(first)
                with pytest.raises(WebSocketDisconnect) as refused:
                    browser.receive_text()
                assert refused.value.code == 4401
        assert seen == []

        with client.websocket_connect("/v1/live") as browser:
            browser.send_json({"type": "ticket", "value": ticket})
            assert browser.receive_json() == {"type": "ready", "value": "webrtc,mse"}
            browser.send_json({"type": "hls", "value": ""})
            browser.send_json({"type": "mse", "value": "avc1"})
            assert browser.receive_json() == {"type": "mse", "value": "video/mp4"}
            assert browser.receive_bytes() == b"picture"
    assert seen == [("/api/ws?src=cola", "viewer-"), "mse"]
    get_settings.cache_clear()
