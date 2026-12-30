"""Home Assistant as the controls see it: all the states, and one service call."""
from __future__ import annotations

from typing import Any

import httpx

from ha_api import mock_home
from ha_api.config import Settings
from ha_api.controls import ControlError, call_service


async def fetch_states(client: httpx.AsyncClient, settings: Settings) -> dict[str, dict[str, Any]]:
    if settings.ha_mode == "mock":
        return mock_home.states()
    response = await client.get(
        f"{settings.ha_base_url.rstrip('/')}/api/states",
        headers={"Authorization": f"Bearer {settings.ha_token}"},
    )
    response.raise_for_status()
    return {str(item["entity_id"]): item for item in response.json()}


async def read_states(settings: Settings) -> dict[str, dict[str, Any]]:
    try:
        async with httpx.AsyncClient(timeout=settings.ha_timeout_seconds) as client:
            return await fetch_states(client, settings)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        raise ControlError(502, "Home Assistant could not be read") from error


async def run(settings: Settings, call: tuple[str, str, dict[str, Any]]) -> None:
    if settings.ha_mode == "mock":
        mock_home.apply(call)
        return
    async with httpx.AsyncClient(timeout=settings.ha_timeout_seconds) as client:
        await call_service(client, settings, call)
