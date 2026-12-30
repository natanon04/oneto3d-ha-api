import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, WebSocket
from fastapi.responses import Response
from pydantic import BaseModel, Field, StrictBool

from ha_api.auth import require_api_key, require_pdf_render_secret
from ha_api.camera import CameraUnavailable, SnapshotCache, camera_entity, cover_entity, mock_snapshot
from ha_api import mock_home
from ha_api.config import get_settings
from ha_api.controls import ControlError, fan_call, fan_detail, fan_prefix, light_call
from ha_api.cups import CupsError, decode_pdf_base64, submit_pdf
from ha_api.gotenberg import gotenberg_ready, html_to_pdf
from ha_api.ha_client import read_printer
from ha_api.home import read_states, run
from ha_api.live import LiveError, LiveVideo
from ha_api.watcher import watch_printers


class DocumentPrintRequest(BaseModel):
    job_id: str = Field(min_length=1, max_length=128)
    queue: str = Field(min_length=1, max_length=64)
    pdf_base64: str = Field(min_length=8)
    media: str | None = Field(default=None, max_length=64)
    title: str | None = Field(default=None, max_length=127)


class LightRequest(BaseModel):
    on: StrictBool


class FanRequest(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    value: StrictBool | float | str | None = None


class HtmlToPdfRequest(BaseModel):
    html: str = Field(min_length=1, max_length=12_000_000)
    paper_width_mm: float = Field(ge=20, le=400)
    paper_height_mm: float = Field(ge=20, le=400)


def create_app() -> FastAPI:
    settings = get_settings()
    live = LiveVideo(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop_event = asyncio.Event()
        task = asyncio.create_task(watch_printers(stop_event))
        await live.start()
        try:
            yield
        finally:
            await live.stop()
            stop_event.set()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    application = FastAPI(
        title="Oneto3D HA API",
        description="Printer telemetry, HTML-to-PDF, and CUPS printing for admin.oneto3d.com and app.oneto3d.com.",
        docs_url="/docs" if settings.ha_enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.ha_enable_docs else None,
        lifespan=lifespan,
    )

    snapshots = SnapshotCache()

    def _printers() -> list[dict]:
        printers = get_settings().printers()
        if get_settings().ha_mode == "mock" and not printers:
            return [{"id": "p2s", "name": "Bambu P2S"}]
        return printers

    @application.get("/health", tags=["health"])
    async def health() -> dict:
        current = get_settings()
        engine = "mock" if current.ha_mode == "mock" else "gotenberg"
        ready = await gotenberg_ready(current)
        return {"status": "ok", "pdf": {"ready": ready, "engine": engine}}

    @application.get("/v1/printers", tags=["printers"])
    async def list_printers(_: None = Depends(require_api_key)) -> dict:
        items = []
        for printer in _printers():
            items.append(await read_printer(get_settings(), printer))
        return {"items": items}

    @application.get("/v1/printers/{ha_device_id}", tags=["printers"])
    async def get_printer(ha_device_id: str, _: None = Depends(require_api_key)) -> dict:
        printer = next((item for item in _printers() if str(item.get("id")) == ha_device_id), None)
        if printer is None:
            raise HTTPException(status_code=404, detail="printer not found")
        return await read_printer(get_settings(), printer)

    @application.get(
        "/v1/printers/{ha_device_id}/snapshot",
        tags=["printers"],
        response_class=Response,
        responses={200: {"content": {"image/jpeg": {}}}, 503: {"description": "Camera gives no picture"}},
    )
    async def get_snapshot(ha_device_id: str, _: None = Depends(require_api_key)) -> Response:
        return await _picture(ha_device_id, camera_entity, "printer has no camera")

    @application.get(
        "/v1/printers/{ha_device_id}/cover",
        tags=["printers"],
        response_class=Response,
        responses={200: {"content": {"image/png": {}}}, 503: {"description": "No picture of the job"}},
    )
    async def get_cover(ha_device_id: str, _: None = Depends(require_api_key)) -> Response:
        return await _picture(ha_device_id, cover_entity, "printer has no job picture")

    async def _picture(ha_device_id: str, entity_of: Callable[[dict], str | None], missing: str) -> Response:
        printer = next((item for item in _printers() if str(item.get("id")) == ha_device_id), None)
        if printer is None:
            raise HTTPException(status_code=404, detail="printer not found")
        current = get_settings()
        if current.ha_mode == "mock":
            content, media_type = mock_snapshot()
        else:
            entity_id = entity_of(printer)
            if entity_id is None:
                raise HTTPException(status_code=404, detail=missing)
            try:
                async with httpx.AsyncClient() as client:
                    content, media_type = await snapshots.read(client, current, entity_id)
            except CameraUnavailable as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
        return Response(content=content, media_type=media_type, headers={"Cache-Control": "no-store"})

    @application.post("/v1/printers/{ha_device_id}/live", tags=["printers"])
    async def start_live(ha_device_id: str, _: None = Depends(require_api_key)) -> dict:
        """A one-time ticket for the WebSocket at /v1/live. It lasts a minute."""
        try:
            return {"ticket": await live.issue_ticket(ha_device_id), "modes": live.modes}
        except LiveError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    @application.websocket("/v1/live")
    async def watch_live(browser: WebSocket) -> None:
        await live.serve(browser)

    def _controlled(ha_device_id: str) -> dict:
        printer = next((item for item in _printers() if str(item.get("id")) == ha_device_id), None)
        if printer is None:
            raise HTTPException(status_code=404, detail="printer not found")
        return mock_home.printer(printer) if get_settings().ha_mode == "mock" else printer

    @application.post("/v1/printers/{ha_device_id}/light", tags=["controls"])
    async def set_light(ha_device_id: str, body: LightRequest, _: None = Depends(require_api_key)) -> dict:
        try:
            await run(get_settings(), light_call(_controlled(ha_device_id), body.on))
        except ControlError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
        return {"ok": True}

    @application.get("/v1/printers/{ha_device_id}/fan", tags=["controls"])
    async def get_fan(ha_device_id: str, _: None = Depends(require_api_key)) -> dict:
        prefix = fan_prefix(_controlled(ha_device_id))
        if prefix is None:
            raise HTTPException(status_code=404, detail="printer has no chamber fan")
        try:
            return fan_detail(await read_states(get_settings()), prefix)
        except ControlError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    @application.post("/v1/printers/{ha_device_id}/fan", tags=["controls"])
    async def set_fan(ha_device_id: str, body: FanRequest, _: None = Depends(require_api_key)) -> dict:
        printer = _controlled(ha_device_id)
        try:
            states = await read_states(get_settings())
            await run(get_settings(), fan_call(states, printer, body.key, body.value))
        except ControlError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
        return {"ok": True}

    @application.post(
        "/v1/html-to-pdf",
        tags=["pdf"],
        response_class=Response,
        responses={200: {"content": {"application/pdf": {}}}},
    )
    async def create_html_pdf(
        body: HtmlToPdfRequest,
        _: None = Depends(require_pdf_render_secret),
    ) -> Response:
        try:
            pdf = await html_to_pdf(
                get_settings(),
                body.html,
                body.paper_width_mm,
                body.paper_height_mm,
            )
        except RuntimeError as error:
            raise HTTPException(status_code=502, detail=str(error)[:300]) from error
        return Response(content=pdf, media_type="application/pdf")

    @application.post("/v1/document-prints", tags=["cups"])
    async def create_document_print(
        body: DocumentPrintRequest,
        _: None = Depends(require_api_key),
    ) -> dict:
        settings = get_settings()
        try:
            queues = settings.cups_queues()
        except ValueError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error
        if body.queue not in queues:
            raise HTTPException(status_code=400, detail="printer queue is not allowed")
        try:
            pdf = decode_pdf_base64(body.pdf_base64)
        except CupsError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
        title = body.title or body.job_id
        if settings.ha_mode == "mock":
            return {"cups_job_id": f"{body.queue}-mock", "queue": body.queue, "job_id": body.job_id}
        try:
            cups_job_id = await submit_pdf(
                server=settings.cups_server,
                port=settings.cups_port,
                queue=body.queue,
                pdf=pdf,
                title=title,
                media=body.media,
                timeout_seconds=settings.cups_timeout_seconds,
            )
        except CupsError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error)) from error
        return {"cups_job_id": cups_job_id, "queue": body.queue, "job_id": body.job_id}

    return application


app = create_app()
