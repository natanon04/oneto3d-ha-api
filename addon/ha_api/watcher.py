from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from ha_api.config import Settings, get_settings
from ha_api.ha_client import read_printer

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"PRINTING", "PAUSED", "FINISHED"}


def printer_signature(status: dict[str, Any]) -> tuple[str | None, str | None]:
    return (status.get("status"), status.get("task_name"))


def should_notify(
    previous: tuple[str | None, str | None] | None,
    current: dict[str, Any],
) -> bool:
    signature = printer_signature(current)
    if previous is None:
        return current.get("status") in ACTIVE_STATUSES
    return previous != signature


def configured_printers(settings: Settings) -> list[dict[str, Any]]:
    printers = settings.printers()
    if settings.ha_mode == "mock" and not printers:
        return [{"id": "p2s", "name": "Bambu P2S"}]
    return printers


async def post_printer_webhook(settings: Settings, printer_id: str) -> bool:
    if not settings.ha_webhook_url or not settings.ha_webhook_secret:
        return False
    try:
        async with httpx.AsyncClient(timeout=settings.ha_timeout_seconds) as client:
            response = await client.post(
                settings.ha_webhook_url,
                headers={
                    "Authorization": f"Bearer {settings.ha_webhook_secret}",
                    "content-type": "application/json",
                },
                json={"printer_id": printer_id},
            )
        if response.status_code >= 400:
            logger.warning("HA printer webhook failed for %s: HTTP %s", printer_id, response.status_code)
            return False
        return True
    except Exception:
        logger.exception("HA printer webhook failed for %s", printer_id)
        return False


async def watch_printers(stop_event: asyncio.Event) -> None:
    previous: dict[str, tuple[str | None, str | None]] = {}
    while not stop_event.is_set():
        settings = get_settings()
        if settings.ha_webhook_url and settings.ha_webhook_secret:
            for printer in configured_printers(settings):
                printer_id = str(printer["id"])
                try:
                    status = await read_printer(settings, printer, telemetry=False)
                except Exception:
                    logger.exception("HA printer watch failed for %s", printer_id)
                    continue
                signature = printer_signature(status)
                if should_notify(previous.get(printer_id), status):
                    posted = await post_printer_webhook(settings, printer_id)
                    if posted:
                        previous[printer_id] = signature
                else:
                    previous[printer_id] = signature
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=max(1.0, settings.ha_watch_interval_seconds))
        except TimeoutError:
            continue
