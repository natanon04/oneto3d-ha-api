import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from ha_api.camera import CameraUnavailable, SnapshotCache, camera_entity, cover_entity, fetch_snapshot
from ha_api.config import Settings, get_settings
from ha_api.main import create_app

JPEG = b"\xff\xd8\xff\xe0picture"


def run(reply, action):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await action(client, Settings(ha_base_url="http://ha", ha_token="t"))

    return asyncio.run(go())


def test_the_camera_is_found_from_the_status_entity():
    assert camera_entity({"status_entity": "sensor.cola_print_status"}) == "camera.cola_camera"
    assert camera_entity({"status_entity": "sensor.cola_print_status", "camera_entity": "camera.desk"}) == "camera.desk"
    assert camera_entity({"camera_entity": "sensor.not_a_camera"}) is None
    assert camera_entity({"id": "cola"}) is None


def test_the_job_picture_comes_from_the_image_entity():
    assert cover_entity({"status_entity": "sensor.cola_print_status"}) == "image.cola_cover_image"
    assert cover_entity({"cover_entity": "camera.not_an_image"}) is None

    def reply(request):
        assert request.url.path == "/api/image_proxy/image.cola_cover_image"
        return httpx.Response(200, content=b"png", headers={"content-type": "image/png"})

    assert run(reply, lambda client, settings: fetch_snapshot(client, settings, "image.cola_cover_image")) == (b"png", "image/png")


def test_viewers_share_one_picture():
    calls = []

    def reply(request):
        calls.append(request.url.path)
        assert request.headers["authorization"] == "Bearer t"
        return httpx.Response(200, content=JPEG, headers={"content-type": "image/jpeg"})

    async def action(client, settings):
        cache = SnapshotCache()
        return await asyncio.gather(*(cache.read(client, settings, "camera.cola_camera") for _ in range(3)))

    assert run(reply, action) == [(JPEG, "image/jpeg")] * 3
    assert calls == ["/api/camera_proxy/camera.cola_camera"]


@pytest.mark.parametrize("response", [
    httpx.Response(500),
    httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"}),
    httpx.Response(200, content=b"", headers={"content-type": "image/jpeg"}),
])
def test_no_picture_is_reported_not_passed_on(response):
    with pytest.raises(CameraUnavailable):
        run(lambda _: response, lambda client, settings: fetch_snapshot(client, settings, "camera.cola_camera"))


def test_a_silent_camera_is_unavailable():
    def reply(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(CameraUnavailable):
        run(reply, lambda client, settings: fetch_snapshot(client, settings, "camera.cola_camera"))


def test_snapshot_route(monkeypatch):
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "mock")
    get_settings.cache_clear()
    client = TestClient(create_app())
    key = {"Authorization": "Bearer dev-key"}
    assert client.get("/v1/printers/p2s/snapshot").status_code == 401
    assert client.get("/v1/printers/other/snapshot", headers=key).json() == {"detail": "printer not found"}
    picture = client.get("/v1/printers/p2s/snapshot", headers=key)
    assert picture.status_code == 200
    assert picture.headers["content-type"] == "image/png"
    assert picture.headers["cache-control"] == "no-store"
    assert client.get("/v1/printers/p2s/cover").status_code == 401
    assert client.get("/v1/printers/p2s/cover", headers=key).status_code == 200
    get_settings.cache_clear()


def test_snapshot_route_says_when_the_camera_is_off(monkeypatch):
    async def off(*_):
        raise CameraUnavailable("camera gave no picture")

    monkeypatch.setattr("ha_api.camera.fetch_snapshot", off)
    monkeypatch.setenv("HA_API_KEY", "dev-key")
    monkeypatch.setenv("HA_MODE", "live")
    monkeypatch.setenv("HA_PRINTERS_JSON", '[{"id":"cola","status_entity":"sensor.cola_print_status"},{"id":"bare"}]')
    get_settings.cache_clear()
    client = TestClient(create_app())
    key = {"Authorization": "Bearer dev-key"}
    assert client.get("/v1/printers/cola/snapshot", headers=key).status_code == 503
    assert client.get("/v1/printers/bare/snapshot", headers=key).json() == {"detail": "printer has no camera"}
    get_settings.cache_clear()
