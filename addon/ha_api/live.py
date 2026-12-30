"""Live video from the printers. go2rtc runs next to this API and is reached only
through a socket file, so the printer's address and access code stay in here.
A viewer needs a one-time ticket, which the admin asks for with the API key."""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import secrets
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from fastapi import WebSocket, WebSocketDisconnect
from websockets.asyncio.client import unix_connect
from websockets.exceptions import WebSocketException

from ha_api.config import Settings

logger = logging.getLogger(__name__)

TICKET_SECONDS = 60
SESSION_SECONDS = 600
MAX_VIEWERS = 3
_TICKET_WAIT_SECONDS = 5
_MAX_TEXT = 65_536
_MAX_FRAGMENT = 8 * 1024 * 1024
_SCHEMES = {"rtsp", "rtsps", "rtspx"}
# go2rtc accepts more than this, including offers that name other servers.
_ALLOWED = {"webrtc/offer", "webrtc/candidate"}
_VIEWER = "viewer-"


class LiveError(Exception):
    def __init__(self, status_code: int, reason: str) -> None:
        super().__init__(reason)
        self.status_code = status_code


def live_sources(settings: Settings) -> dict[str, str]:
    """Printer id to stream address. A mistake turns live video off and is never logged with its value."""
    try:
        items = json.loads(settings.live_sources_json or "[]")
        return {str(item["id"]): _address(item) for item in items}
    except (ValueError, KeyError, TypeError, AttributeError):
        logger.error("live_sources_json is not valid, live video is off")
        return {}


def _address(item: dict[str, Any]) -> str:
    if item.get("url"):
        url = str(item["url"])
        if urlsplit(url).scheme not in _SCHEMES:
            raise ValueError("unsupported stream address")
        return url
    host, code = str(item["host"]).strip(), str(item["access_code"]).strip()
    if not host or not code or any(char in host for char in "/@?# "):
        raise ValueError("host and access_code are required")
    # rtspx is rtsps without a certificate check: the printer signs its own.
    return f"rtspx://bblp:{quote(code, safe='')}@{host}:322/streaming/live/1"


class LiveVideo:
    def __init__(self, settings: Settings) -> None:
        self.sources = live_sources(settings)
        self.websocket_video = settings.live_websocket_fallback
        self._binary = settings.go2rtc_binary
        self._tickets: dict[str, tuple[str, float]] = {}
        self._sessions: set[str] = set()
        self._folder: Path | None = None
        self._task: asyncio.Task[None] | None = None

    @property
    def modes(self) -> str:
        return "webrtc,mse" if self.websocket_video else "webrtc"

    @property
    def _socket(self) -> str:
        return str(self._folder / "go2rtc.sock") if self._folder else ""

    # -- go2rtc -----------------------------------------------------------

    async def start(self) -> None:
        if not self.sources:
            return
        if not shutil.which(self._binary):
            logger.error("go2rtc is not installed, live video is off")
            self.sources = {}
            return
        self._folder = Path(tempfile.mkdtemp(prefix="live-"))
        config = self._folder / "go2rtc.yaml"
        with os.fdopen(os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            json.dump(self._config(), file)
        self._task = asyncio.create_task(self._keep_running(config))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)

    def _config(self) -> dict[str, Any]:
        return {
            "app": {"modules": ["api", "ws", "rtsp", "webrtc", "mp4"]},
            "log": {"level": "warn"},
            "api": {"listen": "", "unix_listen": self._socket, "allow_paths": ["/api/ws", "/api/streams"]},
            "rtsp": {"listen": ""},
            # Only TCP gets a fixed port. With a fixed UDP port go2rtc cannot learn its outside address.
            "webrtc": {"listen": ":18556/tcp", "ice_servers": [{"urls": ["stun:stun.cloudflare.com:3478"]}]},
            "streams": self.sources,
        }

    async def _keep_running(self, config: Path) -> None:
        wait = 1.0
        while True:
            Path(self._socket).unlink(missing_ok=True)
            started = time.monotonic()
            process = await asyncio.create_subprocess_exec(self._binary, "-config", str(config))
            try:
                code = await process.wait()
            finally:
                if process.returncode is None:
                    process.terminate()
                    try:
                        await asyncio.wait_for(process.wait(), 5)
                    except TimeoutError:
                        process.kill()
            wait = 1.0 if time.monotonic() - started > 60 else min(wait * 2, 30.0)
            logger.warning("go2rtc stopped with %s, starting it again", code)
            await asyncio.sleep(wait)

    async def _viewers(self) -> int:
        """Open connections, plus the direct ones that no longer need this API."""
        try:
            async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=self._socket), timeout=3) as client:
                response = await client.get("http://go2rtc/api/streams")
                response.raise_for_status()
                streams = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise LiveError(503, "live video is starting") from error
        return len(direct_viewers(streams) | self._sessions)

    # -- tickets ----------------------------------------------------------

    async def issue_ticket(self, printer_id: str) -> str:
        if printer_id not in self.sources:
            raise LiveError(404, "live video is not set up")
        if await self._viewers() >= MAX_VIEWERS:
            raise LiveError(429, "too many viewers")
        now = time.monotonic()
        self._tickets = {key: value for key, value in self._tickets.items() if value[1] > now}
        ticket = secrets.token_urlsafe(32)
        self._tickets[ticket] = (printer_id, now + TICKET_SECONDS)
        return ticket

    def use_ticket(self, ticket: str) -> str | None:
        printer_id, expires = self._tickets.pop(ticket, ("", 0.0))
        return printer_id if expires > time.monotonic() else None

    # -- one viewer -------------------------------------------------------

    async def serve(self, browser: WebSocket) -> None:
        await browser.accept()
        printer_id = await self._admit(browser)
        if printer_id is None:
            await _close(browser, 4401)
            return
        viewer = _VIEWER + secrets.token_hex(8)
        self._sessions.add(viewer)
        ready = False
        try:
            async with (
                asyncio.timeout(SESSION_SECONDS),
                unix_connect(
                    self._socket,
                    f"ws://go2rtc/api/ws?src={quote(printer_id, safe='')}",
                    user_agent_header=viewer,
                    max_size=_MAX_FRAGMENT,
                    compression=None,
                    open_timeout=5,
                ) as player,
            ):
                await browser.send_json({"type": "ready", "value": self.modes})
                ready = True
                await self._relay(browser, player)
            await _close(browser, 1000)
        except TimeoutError:
            # Only a session that was running can run out of time.
            await _close(browser, 4408 if ready else 1011)
        except (OSError, WebSocketException, WebSocketDisconnect, RuntimeError):
            await _close(browser, 1011)
        finally:
            self._sessions.discard(viewer)

    async def _admit(self, browser: WebSocket) -> str | None:
        try:
            first = json.loads(await asyncio.wait_for(browser.receive_text(), _TICKET_WAIT_SECONDS))
            return self.use_ticket(str(first["value"])) if first["type"] == "ticket" else None
        except (TimeoutError, ValueError, KeyError, TypeError, WebSocketDisconnect):
            return None

    async def _relay(self, browser: WebSocket, player: Any) -> None:
        async def upstream() -> None:
            while True:
                text = await browser.receive_text()
                message = allowed_message(text, self.websocket_video)
                if message:
                    await player.send(message)

        async def downstream() -> None:
            async for data in player:
                await (browser.send_bytes(data) if isinstance(data, bytes) else browser.send_text(data))

        tasks = [asyncio.create_task(upstream()), asyncio.create_task(downstream())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


def direct_viewers(streams: dict[str, Any]) -> set[str]:
    """A direct connection that was blocked stays listed for half a minute, without bytes_send."""
    return {
        str(consumer["user_agent"])
        for stream in streams.values()
        for consumer in (stream or {}).get("consumers") or []
        if str(consumer.get("user_agent", "")).startswith(_VIEWER) and consumer.get("bytes_send")
    }


def allowed_message(text: str, websocket_video: bool) -> str | None:
    if len(text) > _MAX_TEXT:
        return None
    try:
        message = json.loads(text)
        kind, value = message["type"], message.get("value", "")
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if not isinstance(value, str) or not (kind in _ALLOWED or (kind == "mse" and websocket_video)):
        return None
    return json.dumps({"type": kind, "value": value})


async def _close(browser: WebSocket, code: int) -> None:
    with contextlib.suppress(RuntimeError, WebSocketDisconnect):
        await browser.close(code)
