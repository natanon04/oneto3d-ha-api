import httpx

from ha_api.config import Settings

MOCK_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<>\n%%EOF\n"


def _convert_url(settings: Settings) -> str:
    return f"{settings.gotenberg_url.rstrip('/')}/forms/chromium/convert/html"


async def gotenberg_ready(settings: Settings) -> bool:
    if settings.ha_mode == "mock":
        return True
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{settings.gotenberg_url.rstrip('/')}/health")
        return response.status_code == 200
    except httpx.HTTPError:
        return False


async def html_to_pdf(settings: Settings, html: str, width_mm: float, height_mm: float) -> bytes:
    if settings.ha_mode == "mock":
        return MOCK_PDF
    data = {
        "paperWidth": str(width_mm / 25.4),
        "paperHeight": str(height_mm / 25.4),
        "marginTop": "0",
        "marginBottom": "0",
        "marginLeft": "0",
        "marginRight": "0",
        "printBackground": "true",
    }
    files = {"files": ("index.html", html.encode("utf-8"), "text/html")}
    try:
        async with httpx.AsyncClient(timeout=settings.gotenberg_timeout_seconds) as client:
            response = await client.post(_convert_url(settings), data=data, files=files)
    except httpx.HTTPError as error:
        raise RuntimeError(f"gotenberg unreachable: {error}") from error
    if response.status_code >= 400:
        raise RuntimeError(response.text[:300] or f"gotenberg HTTP {response.status_code}")
    if not response.content.startswith(b"%PDF"):
        raise RuntimeError("gotenberg did not return a PDF")
    return response.content
