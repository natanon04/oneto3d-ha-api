import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from ha_api.auth import require_api_key
from ha_api.config import get_settings
from ha_api.cups import CupsError, decode_pdf_base64, submit_pdf
from ha_api.ha_client import read_printer
from ha_api.watcher import watch_printers


class DocumentPrintRequest(BaseModel):
    job_id: str = Field(min_length=1, max_length=128)
    queue: str = Field(min_length=1, max_length=64)
    pdf_base64: str = Field(min_length=8)
    media: str | None = Field(default=None, max_length=64)
    title: str | None = Field(default=None, max_length=127)


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop_event = asyncio.Event()
        task = asyncio.create_task(watch_printers(stop_event))
        try:
            yield
        finally:
            stop_event.set()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    application = FastAPI(
        title="Oneto3D HA API",
        docs_url="/docs" if settings.ha_enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.ha_enable_docs else None,
        lifespan=lifespan,
    )

    def _printers() -> list[dict]:
        printers = get_settings().printers()
        if get_settings().ha_mode == "mock" and not printers:
            return [{"id": "p2s", "name": "Bambu P2S"}]
        return printers

    @application.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @application.get("/v1/printers")
    async def list_printers(_: None = Depends(require_api_key)) -> dict:
        items = []
        for printer in _printers():
            items.append(await read_printer(get_settings(), printer))
        return {"items": items}

    @application.get("/v1/printers/{ha_device_id}")
    async def get_printer(ha_device_id: str, _: None = Depends(require_api_key)) -> dict:
        printer = next((item for item in _printers() if str(item.get("id")) == ha_device_id), None)
        if printer is None:
            raise HTTPException(status_code=404, detail="printer not found")
        return await read_printer(get_settings(), printer)

    @application.post("/v1/document-prints")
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
