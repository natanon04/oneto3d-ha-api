from fastapi import Depends, FastAPI, HTTPException

from ha_api.auth import require_api_key
from ha_api.config import get_settings
from ha_api.ha_client import read_printer


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="Oneto3D HA Tracking API",
        docs_url="/docs" if settings.ha_enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.ha_enable_docs else None,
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

    return application


app = create_app()
