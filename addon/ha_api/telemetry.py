"""Temperatures, layers and AMS filament, read from the entities that the
Bambu Lab integration creates. Everything here is optional detail: whatever
Home Assistant does not have is returned as null."""
from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from ha_api.config import Settings

logger = logging.getLogger(__name__)

_TRAY = re.compile(r"sensor\.([a-z0-9_]+)_tray_[1-4]")
_NUMBERS = {
    "nozzle_temp": "nozzle_temperature",
    "nozzle_target": "nozzle_target_temperature",
    "bed_temp": "bed_temperature",
    "bed_target": "bed_target_temperature",
    "chamber_temp": "chamber_temperature",
    "layer": "current_layer",
    "total_layers": "total_layer_count",
}
_MISSING = {None, "", "unknown", "unavailable"}


def _number(value: Any) -> float | None:
    try:
        return None if value in _MISSING else float(value)
    except (TypeError, ValueError):
        return None


def tray_from_state(slot: int, state: dict[str, Any] | None) -> dict[str, Any] | None:
    if state is None or state.get("state") in {"unknown", "unavailable"}:
        return None
    attributes = state.get("attributes") or {}
    color = str(attributes.get("color") or "")
    # The integration gives #RRGGBBAA.
    match = re.match(r"#?([0-9a-fA-F]{6})", color)
    empty = bool(attributes.get("empty")) or str(state.get("state")).lower() == "empty"
    # Without a reading the integration may still send a number.
    remaining = _number(attributes.get("remain")) if attributes.get("remain_enabled", True) else None
    return {
        "slot": slot,
        "material": None if empty else (attributes.get("type") or attributes.get("name") or None),
        "color": f"#{match.group(1).lower()}" if match and not empty else None,
        # -1 means the spool has no tag to measure by.
        "remaining_percent": remaining if remaining is not None and remaining >= 0 and not empty else None,
        "active": bool(attributes.get("active")),
    }


def mock_telemetry() -> dict[str, Any]:
    trays = [("PLA Basic", "#f5f5f5", 82, False), ("PETG Basic", "#1f4fd8", 46, True), ("PLA Matte", "#2e9e4f", 12, False)]
    return {
        "nozzle_temp": 249.6, "nozzle_target": 250.0, "bed_temp": 69.8, "bed_target": 70.0, "chamber_temp": 38.0,
        "layer": 124.0, "total_layers": 200.0, "speed_profile": "standard",
        "ams": [
            {"slot": i + 1, "material": m, "color": c, "remaining_percent": float(r), "active": a}
            for i, (m, c, r, a) in enumerate(trays)
        ] + [{"slot": 4, "material": None, "color": None, "remaining_percent": None, "active": False}],
        "external_spool": None,
    }


def _external_spool(states: dict[str, dict[str, Any]], prefix: str) -> dict[str, Any] | None:
    """The spool on the holder outside the AMS, as slot 0."""
    found = sorted(name for name in states if name.startswith("sensor.") and name.endswith("_external_spool"))
    own = [name for name in found if name.startswith(f"sensor.{prefix}_")]
    name = own[0] if own else found[0] if len(found) == 1 else None
    return tray_from_state(0, states[name]) if name else None


def _tray_groups(states: dict[str, dict[str, Any]], prefix: str) -> list[str]:
    """Entity names of the AMS units, without the _tray_N ending. An AMS that is
    not named after the printer is used only when there is exactly one."""
    groups: set[str] = set()
    for entity_id, state in states.items():
        match = _TRAY.fullmatch(entity_id)
        if match and "remain" in (state.get("attributes") or {}):
            groups.add(match.group(1))
    own = sorted(name for name in groups if name.startswith(f"{prefix}_"))
    return own or (list(groups) if len(groups) == 1 else [])


def entity_prefix(printer: dict[str, Any]) -> str:
    """"cola" from sensor.cola_print_status, unless `telemetry_prefix` says otherwise."""
    status_entity = str(printer.get("status_entity") or "")
    prefix = str(printer.get("telemetry_prefix") or "")
    if not prefix and status_entity.startswith("sensor.") and status_entity.endswith("_print_status"):
        prefix = status_entity.removeprefix("sensor.").removesuffix("_print_status")
    return prefix


def tray_groups_and_spool(states: dict[str, dict[str, Any]], printer: dict[str, Any]) -> list[dict[str, Any]]:
    """Every loaded place filament can come from: the AMS slots, then the outside spool as slot 0."""
    prefix = entity_prefix(printer)
    if not prefix:
        return []
    ams = str(printer.get("ams_prefix") or "")
    trays = []
    for unit, group in enumerate([ams] if ams else _tray_groups(states, prefix)):
        for slot in range(1, 5):
            tray = tray_from_state(unit * 4 + slot, states.get(f"sensor.{group}_tray_{slot}"))
            if tray:
                trays.append(tray)
    external = _external_spool(states, prefix)
    return trays + ([external] if external else [])


async def read_telemetry(
    client: httpx.AsyncClient, settings: Settings, printer: dict[str, Any], states: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any] | None:
    """The entity prefix comes from status_entity: sensor.cola_print_status reads
    sensor.cola_nozzle_temperature and so on. `telemetry_prefix` and `ams_prefix`
    in ha_printers_json override what is found."""
    prefix = entity_prefix(printer)
    if not prefix:
        return None

    if states is None:
        try:
            response = await client.get(
                f"{settings.ha_base_url.rstrip('/')}/api/states",
                headers={"Authorization": f"Bearer {settings.ha_token}"},
            )
            response.raise_for_status()
            states = {str(item["entity_id"]): item for item in response.json()}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            logger.warning("printer telemetry could not be read")
            return None

    numbers = {key: _number((states.get(f"sensor.{prefix}_{name}") or {}).get("state")) for key, name in _NUMBERS.items()}
    speed = (states.get(f"sensor.{prefix}_speed_profile") or {}).get("state")
    spools = tray_groups_and_spool(states, printer)
    return {
        **numbers,
        "speed_profile": None if speed in _MISSING else str(speed),
        "ams": [spool for spool in spools if spool["slot"]],
        "external_spool": next((spool for spool in spools if not spool["slot"]), None),
    }
