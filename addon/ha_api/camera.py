"""Still pictures from the printer's camera and of the job, read through Home Assistant so the
printer's address and access code never leave the house."""
from __future__ import annotations

import asyncio
import base64
import time
from typing import Any

import httpx

from ha_api.config import Settings
from ha_api.telemetry import entity_prefix

# Home Assistant itself gives up on a camera after 10 seconds.
_TIMEOUT_SECONDS = 12.0
# Several open dashboards share one picture instead of each asking the printer.
_FRESH_SECONDS = 4.0
_MAX_BYTES = 5_000_000
_TYPES = {"image/jpeg", "image/png"}

_MOCK_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)

Snapshot = tuple[bytes, str]


class CameraUnavailable(Exception):
    """The camera exists but gives no picture, usually because LAN Only Liveview is off."""


class SnapshotCache:
    def __init__(self) -> None:
        self._taken: dict[str, tuple[float, Snapshot]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def read(self, client: httpx.AsyncClient, settings: Settings, entity_id: str) -> Snapshot:
        async with self._locks.setdefault(entity_id, asyncio.Lock()):
            taken = self._taken.get(entity_id)
            if taken and time.monotonic() - taken[0] < _FRESH_SECONDS:
                return taken[1]
            snapshot = await fetch_snapshot(client, settings, entity_id)
            self._taken[entity_id] = (time.monotonic(), snapshot)
            return snapshot


def camera_entity(printer: dict[str, Any]) -> str | None:
    """camera.cola_camera from sensor.cola_print_status, unless `camera_entity` says otherwise."""
    chosen = str(printer.get("camera_entity") or "")
    if chosen:
        return chosen if chosen.startswith("camera.") else None
    prefix = entity_prefix(printer)
    return f"camera.{prefix}_camera" if prefix else None


def cover_entity(printer: dict[str, Any]) -> str | None:
    """image.cola_cover_image, the rendered picture of the job, unless `cover_entity` says otherwise."""
    chosen = str(printer.get("cover_entity") or "")
    if chosen:
        return chosen if chosen.startswith("image.") else None
    prefix = entity_prefix(printer)
    return f"image.{prefix}_cover_image" if prefix else None


async def fetch_snapshot(client: httpx.AsyncClient, settings: Settings, entity_id: str) -> Snapshot:
    domain = entity_id.partition(".")[0]
    try:
        response = await client.get(
            f"{settings.ha_base_url.rstrip('/')}/api/{domain}_proxy/{entity_id}",
            headers={"Authorization": f"Bearer {settings.ha_token}"},
            timeout=_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as error:
        raise CameraUnavailable("camera did not answer") from error
    media_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if response.status_code != 200 or media_type not in _TYPES or not 0 < len(response.content) <= _MAX_BYTES:
        raise CameraUnavailable("camera gave no picture")
    return response.content, media_type


def mock_snapshot() -> Snapshot:
    return _MOCK_PNG, "image/png"
