from fastapi import Header, HTTPException

from ha_api.config import get_settings


def require_api_key(authorization: str | None = Header(default=None)) -> None:
    settings = get_settings()
    if not settings.ha_api_key:
        raise HTTPException(status_code=503, detail="HA API key is not configured")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing API key")
    token = authorization[7:].strip()
    if token != settings.ha_api_key:
        raise HTTPException(status_code=401, detail="invalid API key")
