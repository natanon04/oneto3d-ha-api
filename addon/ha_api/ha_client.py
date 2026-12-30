from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from ha_api import mock_home
from ha_api.config import Settings
from ha_api.controls import fan_prefix, fan_summary, light_state
from ha_api.fan_monitor import monitor
from ha_api.home import fetch_states
from ha_api.telemetry import mock_telemetry, read_telemetry


def _as_float(value: Any) -> float | None:
    if value in (None, "", "unknown", "unavailable"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_int(value: Any) -> int | None:
    number = _as_float(value)
    if number is None:
        return None
    return int(round(number))


def _parse_time(value: Any) -> str | None:
    if not value or value in {"unknown", "unavailable"}:
        return None
    return str(value)


def normalize_status(raw: str | None) -> str:
    value = (raw or "").strip().lower()
    if value in {"printing", "running", "prepare", "slicing"}:
        return "PRINTING"
    if value in {"pause", "paused"}:
        return "PAUSED"
    if value in {"finish", "finished", "complete", "completed", "idle", "ready"}:
        return "IDLE" if value in {"idle", "ready"} else "FINISHED"
    if value in {"failed", "error"}:
        return "ERROR"
    if value in {"offline", "unavailable"}:
        return "OFFLINE"
    return "UNKNOWN"


def controls_of(states: dict[str, dict[str, Any]], printer: dict[str, Any]) -> dict[str, Any]:
    """The chamber light and fan, each null when this printer has none."""
    prefix = fan_prefix(printer)
    fan = {**fan_summary(states, prefix), "alarms": monitor.active(str(printer["id"]))} if prefix else None
    return {"light": light_state(states, printer), "fan": fan}


def mock_printer(printer_id: str, name: str) -> dict[str, Any]:
    now = datetime.now(UTC).isoformat()
    return {
        "id": printer_id,
        "name": name,
        "status": "PRINTING",
        "progress_percent": 62,
        "remaining_min": 40,
        "started_at": now,
        "finished_at": None,
        "error": None,
        "online": True,
        "task_name": "quote-job",
        "telemetry": mock_telemetry(),
    }


_MINUTES = {"d": 1440, "h": 60, "min": 1, "s": 1 / 60}


async def read_state(client: httpx.AsyncClient, settings: Settings, entity_id: str | None) -> dict[str, Any] | None:
    if not entity_id:
        return None
    response = await client.get(
        f"{settings.ha_base_url.rstrip('/')}/api/states/{entity_id}",
        headers={"Authorization": f"Bearer {settings.ha_token}"},
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    payload = response.json()
    return None if payload.get("state") in {None, "unknown", "unavailable"} else payload


async def read_entity(client: httpx.AsyncClient, settings: Settings, entity_id: str | None) -> str | None:
    payload = await read_state(client, settings, entity_id)
    return str(payload["state"]) if payload else None


async def read_minutes(client: httpx.AsyncClient, settings: Settings, entity_id: str | None) -> int | None:
    """Home Assistant shows a duration in the unit chosen for that sensor, often hours."""
    payload = await read_state(client, settings, entity_id)
    value = _as_float(payload["state"]) if payload else None
    if value is None:
        return None
    unit = (payload.get("attributes") or {}).get("unit_of_measurement")
    return round(value * _MINUTES.get(unit, 1))


async def read_printer(settings: Settings, printer: dict[str, Any], *, telemetry: bool = True) -> dict[str, Any]:
    printer_id = str(printer["id"])
    name = str(printer.get("name") or printer_id)
    if settings.ha_mode == "mock":
        return {**mock_printer(printer_id, name), **controls_of(mock_home.states(), mock_home.printer(printer))}

    async with httpx.AsyncClient(timeout=settings.ha_timeout_seconds) as client:
        status_raw = await read_entity(client, settings, printer.get("status_entity"))
        progress = _as_int(await read_entity(client, settings, printer.get("progress_entity")))
        remaining = await read_minutes(client, settings, printer.get("remaining_entity"))
        started = _parse_time(await read_entity(client, settings, printer.get("start_entity")))
        finished = _parse_time(await read_entity(client, settings, printer.get("end_entity")))
        error = await read_entity(client, settings, printer.get("error_entity"))
        task_name = await read_entity(client, settings, printer.get("task_name"))
        states = None
        if telemetry:
            try:
                states = await fetch_states(client, settings)
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                states = None
        extra = await read_telemetry(client, settings, printer, states) if states is not None else None

    status = normalize_status(status_raw)
    return {
        "id": printer_id,
        "name": name,
        "status": status,
        "progress_percent": progress,
        "remaining_min": remaining,
        "started_at": started,
        "finished_at": finished,
        "error": error,
        "online": status != "OFFLINE",
        "task_name": task_name,
        "telemetry": extra,
        **(controls_of(states, printer) if states is not None else {"light": None, "fan": None}),
    }
