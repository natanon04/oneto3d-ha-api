"""The few things the admin may change in Home Assistant: the chamber light and the DIY
chamber fan. The website names a setting from a fixed list, never an entity."""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

import httpx

from ha_api.config import Settings
from ha_api.telemetry import entity_prefix

FAN_STATUS = (
    "chamber_temperature", "rpm", "pwm_percent", "fan_status", "current_mode", "material_type",
    "printing_status", "esp32_temperature", "wifi_rssi", "uptime", "firmware_version", "reset_reason",
    "stall_restart_count",
)
FAN_NUMBERS = (
    "manual_fan_speed", "target_temperature", "fan_start_temperature", "maximum_temperature",
    "auto_fan_boost", "cooldown_fan_speed", "cooldown_time", "hysteresis", "soft_start_duration",
    "failsafe_timeout",
)
FAN_SELECTS = ("fan_mode", "failsafe_action", "edit_material")
FAN_SWITCHES = ("material_enabled",)
# Factory reset is left out on purpose: it cannot be undone.
FAN_BUTTONS = ("test_fan", "reset_alarm", "save_settings", "restart_esp32")
# Home Assistant builds these two ids from the Thai name, so only the ending is stable.
_BY_ENDING = {"edit_material": "select", "material_enabled": "switch"}
# The ESP32 reports its uptime every few seconds. Silence this long means it is gone.
STALE_SECONDS = 180.0
_PREFIX = re.compile(r"[a-z0-9_]+")
_MISSING = {None, "", "unknown", "unavailable"}

States = dict[str, dict[str, Any]]


class ControlError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code


def fan_prefix(printer: dict[str, Any]) -> str | None:
    prefix = str(printer.get("fan_prefix") or "")
    return prefix if _PREFIX.fullmatch(prefix) else None


def light_entity(printer: dict[str, Any]) -> str | None:
    """light.cola_chamber_light from sensor.cola_print_status, unless `light_entity` says otherwise."""
    chosen = str(printer.get("light_entity") or "")
    if chosen:
        return chosen if chosen.startswith("light.") else None
    prefix = entity_prefix(printer)
    return f"light.{prefix}_chamber_light" if prefix else None


def light_state(states: States, printer: dict[str, Any]) -> bool | None:
    state = (states.get(light_entity(printer) or "") or {}).get("state")
    return None if state in _MISSING else state == "on"


def _setting_entity(states: States, prefix: str, key: str) -> str | None:
    domain = _BY_ENDING.get(key) or ("number" if key in FAN_NUMBERS else "select" if key in FAN_SELECTS else "button")
    if key not in _BY_ENDING:
        entity_id = f"{domain}.{prefix}_{key}"
        return entity_id if entity_id in states else None
    pattern = re.compile(rf"{domain}\.{prefix}_(?:[a-z0-9_]+_)?{key}")
    return next((name for name in sorted(states) if pattern.fullmatch(name)), None)


def _value(states: States, entity_id: str) -> Any:
    state = (states.get(entity_id) or {}).get("state")
    return None if state in _MISSING else state


def _number(value: Any) -> float | None:
    try:
        return None if value in _MISSING else float(value)
    except (TypeError, ValueError):
        return None


def fan_online(states: States, prefix: str, now: datetime | None = None) -> bool:
    uptime = states.get(f"sensor.{prefix}_uptime") or {}
    if uptime.get("state") in _MISSING:
        return False
    reported = uptime.get("last_reported") or uptime.get("last_updated")
    if not reported:
        return True
    try:
        seen = datetime.fromisoformat(str(reported))
    except ValueError:
        return True
    return ((now or datetime.now(UTC)) - seen).total_seconds() < STALE_SECONDS


def fan_summary(states: States, prefix: str, now: datetime | None = None) -> dict[str, Any]:
    return {
        "online": fan_online(states, prefix, now),
        "chamber_temp": _number(_value(states, f"sensor.{prefix}_chamber_temperature")),
        "rpm": _number(_value(states, f"sensor.{prefix}_rpm")),
        "pwm_percent": _number(_value(states, f"sensor.{prefix}_pwm_percent")),
        "mode": _value(states, f"select.{prefix}_fan_mode"),
        "stalled": _value(states, f"binary_sensor.{prefix}_fan_stalled") == "on",
    }


def fan_detail(states: States, prefix: str) -> dict[str, Any]:
    settings: list[dict[str, Any]] = []
    for key in (*FAN_SELECTS, *FAN_SWITCHES, *FAN_NUMBERS):
        entity_id = _setting_entity(states, prefix, key)
        if entity_id is None:
            continue
        attributes = states[entity_id].get("attributes") or {}
        value = _value(states, entity_id)
        if key in FAN_NUMBERS:
            settings.append({
                "key": key, "kind": "number", "value": _number(value),
                "min": _number(attributes.get("min")), "max": _number(attributes.get("max")),
                "step": _number(attributes.get("step")), "unit": attributes.get("unit_of_measurement"),
            })
        elif key in FAN_SELECTS:
            settings.append({"key": key, "kind": "select", "value": value, "options": list(attributes.get("options") or [])})
        else:
            settings.append({"key": key, "kind": "switch", "value": None if value is None else value == "on"})
    return {
        "online": fan_online(states, prefix),
        "status": {key: _value(states, f"sensor.{prefix}_{key}") for key in FAN_STATUS},
        "settings": settings,
        "buttons": [key for key in FAN_BUTTONS if _setting_entity(states, prefix, key)],
    }


def light_call(printer: dict[str, Any], on: bool) -> tuple[str, str, dict[str, Any]]:
    entity_id = light_entity(printer)
    if entity_id is None:
        raise ControlError(404, "printer has no light")
    return "light", "turn_on" if on else "turn_off", {"entity_id": entity_id}


def fan_call(states: States, printer: dict[str, Any], key: str, value: Any) -> tuple[str, str, dict[str, Any]]:
    """The service call for one setting or button, or a ControlError saying why not."""
    prefix = fan_prefix(printer)
    if prefix is None:
        raise ControlError(404, "printer has no chamber fan")
    if key not in (*FAN_NUMBERS, *FAN_SELECTS, *FAN_SWITCHES, *FAN_BUTTONS):
        raise ControlError(400, "unknown fan setting")
    entity_id = _setting_entity(states, prefix, key)
    if entity_id is None or not fan_online(states, prefix) or states[entity_id].get("state") == "unavailable":
        raise ControlError(409, "chamber fan is not connected")
    data: dict[str, Any] = {"entity_id": entity_id}
    attributes = states[entity_id].get("attributes") or {}
    if key in FAN_BUTTONS:
        return "button", "press", data
    if key in FAN_SWITCHES:
        if not isinstance(value, bool):
            raise ControlError(400, "value must be true or false")
        return "switch", "turn_on" if value else "turn_off", data
    if key in FAN_SELECTS:
        if value not in (attributes.get("options") or []):
            raise ControlError(400, "value is not one of the options")
        return "select", "select_option", {**data, "option": value}
    number = None if isinstance(value, bool) else _number(value)
    low, high = _number(attributes.get("min")), _number(attributes.get("max"))
    if number is None or low is None or high is None or not low <= number <= high:
        raise ControlError(400, "value is out of range")
    return "number", "set_value", {**data, "value": number}


async def call_service(client: httpx.AsyncClient, settings: Settings, call: tuple[str, str, dict[str, Any]]) -> None:
    domain, service, data = call
    try:
        response = await client.post(
            f"{settings.ha_base_url.rstrip('/')}/api/services/{domain}/{service}",
            headers={"Authorization": f"Bearer {settings.ha_token}"},
            json=data,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise ControlError(502, "Home Assistant did not accept the command") from error
