"""A pretend Home Assistant for HA_MODE=mock, so the controls can be tried without a printer."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ha_api.controls import FAN_BUTTONS

PRINTER_PREFIX = "mock"
FAN_PREFIX = "mock_fan"
_MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC", "Unknown"]


def _entity(state: Any, **attributes: Any) -> dict[str, Any]:
    return {"state": str(state), "attributes": attributes}


def _initial() -> dict[str, dict[str, Any]]:
    fan = FAN_PREFIX
    states = {
        f"sensor.{PRINTER_PREFIX}_print_status": _entity("running"),
        f"sensor.{PRINTER_PREFIX}_chamber_temperature": _entity(38),
        f"light.{PRINTER_PREFIX}_chamber_light": _entity("on"),
        f"binary_sensor.{fan}_fan_stalled": _entity("off"),
        f"select.{fan}_fan_mode": _entity("Auto", options=["Auto", "Manual", "Off"]),
        f"select.{fan}_failsafe_action": _entity("Keep Last State", options=["Fan Off", "Fan 50%", "Fan 100%", "Keep Last State"]),
        f"select.{fan}_edit_material": _entity("PETG", options=_MATERIALS),
        f"switch.{fan}_material_enabled": _entity("on"),
    }
    sensors = {
        "chamber_temperature": 38.0, "rpm": 7080, "pwm_percent": 70, "fan_status": "Running", "current_mode": "Auto",
        "material_type": "PETG", "printing_status": "Printing", "esp32_temperature": 60.9, "wifi_rssi": -14,
        "uptime": 243127, "firmware_version": "1.0.0", "reset_reason": "Power On", "stall_restart_count": 0,
    }
    states.update({f"sensor.{fan}_{key}": _entity(value) for key, value in sensors.items()})
    for key, value, low, high, step, unit in (
        ("manual_fan_speed", 100, 0, 100, 1, "%"), ("target_temperature", 40, 20, 90, 1, "°C"),
        ("fan_start_temperature", 40, 15, 90, 1, "°C"), ("maximum_temperature", 44, 20, 100, 1, "°C"),
        ("auto_fan_boost", 0, 0, 70, 1, "%"), ("cooldown_fan_speed", 30, 0, 100, 1, "%"),
        ("cooldown_time", 10, 0, 60, 5, "min"), ("hysteresis", 2.0, 0.5, 10, 0.5, "°C"),
        ("soft_start_duration", 1.0, 0, 5, 0.5, "s"), ("failsafe_timeout", 90, 60, 120, 5, "s"),
    ):
        states[f"number.{fan}_{key}"] = _entity(value, min=low, max=high, step=step, unit_of_measurement=unit)
    states.update({f"button.{fan}_{key}": _entity("unknown") for key in FAN_BUTTONS})
    return states


_states = _initial()


def reset() -> None:
    global _states
    _states = _initial()


def printer(configured: dict[str, Any]) -> dict[str, Any]:
    """The configured printer, pointed at the pretend entities."""
    return {
        **configured,
        "status_entity": f"sensor.{PRINTER_PREFIX}_print_status",
        "light_entity": f"light.{PRINTER_PREFIX}_chamber_light",
        "telemetry_prefix": PRINTER_PREFIX,
        "fan_prefix": FAN_PREFIX,
    }


def states() -> dict[str, dict[str, Any]]:
    _states[f"sensor.{FAN_PREFIX}_uptime"]["last_reported"] = datetime.now(UTC).isoformat()
    return _states


def apply(call: tuple[str, str, dict[str, Any]]) -> None:
    domain, service, data = call
    entity = _states[data["entity_id"]]
    if service in {"turn_on", "turn_off"}:
        entity["state"] = "on" if service == "turn_on" else "off"
    elif domain == "select":
        entity["state"] = str(data["option"])
    elif domain == "number":
        entity["state"] = str(data["value"])
