"""Watches the chamber fan while a job prints. PETG goes soft above the extruder when the
chamber overheats, so a fan that stops must be noticed. Temperature is taken from the
printer itself, so a fault in the fan controller cannot hide it."""
from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any

from ha_api.config import Settings
from ha_api.controls import States, fan_prefix, fan_summary
from ha_api.telemetry import entity_prefix, tray_groups_and_spool

DEFAULT_LIMITS = {"PLA": 45.0, "PETG": 45.0}
BRIDGE_GAP_C = 3.0
HOT_REPEAT_SECONDS = 900.0
_PRINTING = {"PRINTING", "PAUSED"}


def temp_limits(settings: Settings) -> dict[str, float]:
    try:
        chosen = json.loads(settings.fan_temp_limits_json or "{}")
        limits = {str(key).upper(): float(value) for key, value in chosen.items()}
    except (ValueError, TypeError, AttributeError):
        limits = {}
    return limits or DEFAULT_LIMITS


def active_material(states: States, printer: dict[str, Any], prefix: str) -> str | None:
    """The filament the printer says it is feeding, else what the fan was told."""
    spool = next((item for item in tray_groups_and_spool(states, printer) if item["active"] and item["material"]), None)
    return str(spool["material"]) if spool else (states.get(f"sensor.{prefix}_material_type") or {}).get("state")


def conditions(settings: Settings, states: States, printer: dict[str, Any], status: str, now: datetime | None = None) -> dict[str, dict[str, Any]]:
    """What is wrong right now, by code. Empty unless a job is on the printer."""
    prefix = fan_prefix(printer)
    if prefix is None or status not in _PRINTING:
        return {}
    fan = fan_summary(states, prefix, now)
    material = active_material(states, printer, prefix)
    limit = temp_limits(settings).get(re.split(r"[-\s]", (material or "").upper())[0])
    raw = (states.get(f"sensor.{entity_prefix(printer)}_chamber_temperature") or {}).get("state")
    try:
        temp = float(raw)
    except (TypeError, ValueError):
        temp = None
    detail = {"chamber_temp": temp, "limit": limit, "material": material, "rpm": fan["rpm"]}
    found: dict[str, dict[str, Any]] = {}
    if temp is not None and limit is not None and temp > limit:
        found["HOT"] = detail
    if not fan["online"]:
        found["OFFLINE"] = detail
        return found
    if fan["stalled"] or ((fan["pwm_percent"] or 0) > 0 and fan["rpm"] == 0):
        found["STALLED"] = detail
    if temp is not None and fan["chamber_temp"] is not None and abs(temp - fan["chamber_temp"]) > BRIDGE_GAP_C:
        found["BRIDGE"] = detail
    if fan["mode"] == "Off" and limit is not None:
        found["OFF"] = detail
    return found


class FanMonitor:
    """An alarm is raised, and cleared, only after it has held for the delay."""

    def __init__(self) -> None:
        self._since: dict[tuple[str, str], float] = {}
        self._gone: dict[tuple[str, str], float] = {}
        self._raised: dict[tuple[str, str], dict[str, Any]] = {}
        self._sent: dict[tuple[str, str], float] = {}

    def active(self, printer_id: str) -> list[str]:
        return sorted(code for printer, code in self._raised if printer == printer_id)

    def update(self, printer_id: str, found: dict[str, dict[str, Any]], delay: float, printing: bool, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        known = {key for key in (*self._since, *self._raised) if key[0] == printer_id}
        for key in known | {(printer_id, code) for code in found}:
            code = key[1]
            if code in found:
                self._gone.pop(key, None)
                since = self._since.setdefault(key, now)
                if key in self._raised or now - since >= delay:
                    self._raised[key] = found[code]
                continue
            self._since.pop(key, None)
            # The job ending closes everything at once.
            if not printing or now - self._gone.setdefault(key, now) >= delay:
                self._raised.pop(key, None)
                self._gone.pop(key, None)
                self._sent.pop(key, None)

    def due(self, printer_id: str, now: float | None = None) -> list[tuple[str, dict[str, Any]]]:
        """Alarms still to be told. Only overheating is repeated."""
        now = time.monotonic() if now is None else now
        return [
            (code, detail)
            for (printer, code), detail in self._raised.items()
            if printer == printer_id
            and ((printer, code) not in self._sent or (code == "HOT" and now - self._sent[(printer, code)] >= HOT_REPEAT_SECONDS))
        ]

    def delivered(self, printer_id: str, code: str, now: float | None = None) -> None:
        self._sent[(printer_id, code)] = time.monotonic() if now is None else now


monitor = FanMonitor()
