from fastapi import Header, HTTPException

from ha_api.config import get_settings


def _bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing API key")
    return authorization[7:].strip()


def require_api_key(authorization: str | None = Header(default=None)) -> None:
    settings = get_settings()
    if not settings.ha_api_key:
        raise HTTPException(status_code=503, detail="HA API key is not configured")
    if _bearer_token(authorization) != settings.ha_api_key:
        raise HTTPException(status_code=401, detail="invalid API key")


def require_pdf_render_secret(authorization: str | None = Header(default=None)) -> None:
    settings = get_settings()
    if not settings.pdf_render_secret:
        raise HTTPException(status_code=503, detail="PDF render secret is not configured")
    if _bearer_token(authorization) != settings.pdf_render_secret:
        raise HTTPException(status_code=401, detail="invalid API key")
