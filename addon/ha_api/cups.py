from __future__ import annotations

import struct
from urllib.parse import quote

import httpx

IPP_PRINT_JOB = 0x0002
TAG_OPERATION_ATTRIBUTES = 0x01
TAG_JOB_ATTRIBUTES = 0x02
TAG_END = 0x03
TAG_INTEGER = 0x21
TAG_CHARSET = 0x47
TAG_NATURAL_LANGUAGE = 0x48
TAG_NAME = 0x42
TAG_URI = 0x45
TAG_MIME = 0x49
TAG_KEYWORD = 0x44
MAX_PDF_BYTES = 8 * 1024 * 1024


class CupsError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def _attr(tag: int, name: str, value: bytes) -> bytes:
    encoded_name = name.encode("utf-8")
    return (
        struct.pack(">BH", tag, len(encoded_name))
        + encoded_name
        + struct.pack(">H", len(value))
        + value
    )


def encode_print_job(
    *,
    printer_uri: str,
    pdf: bytes,
    title: str,
    media: str | None,
    request_id: int,
) -> bytes:
    body = bytearray()
    body += struct.pack(">BBHI", 1, 1, IPP_PRINT_JOB, request_id)
    body.append(TAG_OPERATION_ATTRIBUTES)
    body += _attr(TAG_CHARSET, "attributes-charset", b"utf-8")
    body += _attr(TAG_NATURAL_LANGUAGE, "attributes-natural-language", b"en")
    body += _attr(TAG_URI, "printer-uri", printer_uri.encode("utf-8"))
    body += _attr(TAG_NAME, "requesting-user-name", b"oneto3d")
    body += _attr(TAG_NAME, "job-name", title.encode("utf-8")[:127])
    body += _attr(TAG_MIME, "document-format", b"application/pdf")
    if media:
        body.append(TAG_JOB_ATTRIBUTES)
        body += _attr(TAG_KEYWORD, "media", media.encode("utf-8"))
    body.append(TAG_END)
    body += pdf
    return bytes(body)


def parse_cups_job_id(payload: bytes, fallback: str) -> str:
    if len(payload) < 8:
        return fallback
    status = struct.unpack(">H", payload[2:4])[0]
    if status >= 0x0400:
        raise CupsError(f"CUPS rejected the job (IPP status 0x{status:04x})")
    offset = 8
    last_name = b""
    while offset < len(payload):
        tag = payload[offset]
        offset += 1
        if tag in (TAG_OPERATION_ATTRIBUTES, TAG_JOB_ATTRIBUTES, 0x04, 0x05):
            continue
        if tag == TAG_END:
            break
        if offset + 2 > len(payload):
            break
        name_len = struct.unpack(">H", payload[offset : offset + 2])[0]
        offset += 2
        name = payload[offset : offset + name_len]
        offset += name_len
        if offset + 2 > len(payload):
            break
        value_len = struct.unpack(">H", payload[offset : offset + 2])[0]
        offset += 2
        value = payload[offset : offset + value_len]
        offset += value_len
        if name:
            last_name = name
        if last_name == b"job-id" and tag == TAG_INTEGER and len(value) == 4:
            return str(struct.unpack(">i", value)[0])
    return fallback


def printer_uri(server: str, port: int, queue: str) -> str:
    host = server.strip()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f"ipp://{host}:{port}/printers/{quote(queue, safe='')}"


def http_printer_url(server: str, port: int, queue: str) -> str:
    host = server.strip()
    return f"http://{host}:{port}/printers/{quote(queue, safe='')}"


def decode_pdf_base64(raw: str) -> bytes:
    import base64

    try:
        pdf = base64.b64decode(raw, validate=True)
    except Exception as error:
        raise CupsError("pdf_base64 is not valid base64", status_code=400) from error
    if len(pdf) > MAX_PDF_BYTES:
        raise CupsError("PDF is larger than 8MB", status_code=400)
    if not pdf.startswith(b"%PDF"):
        raise CupsError("file is not a PDF", status_code=400)
    return pdf


async def submit_pdf(
    *,
    server: str,
    port: int,
    queue: str,
    pdf: bytes,
    title: str,
    media: str | None,
    timeout_seconds: float,
) -> str:
    if not server.strip():
        raise CupsError("CUPS server is not configured", status_code=503)
    request_id = (abs(hash(title)) % 2_000_000_000) + 1
    uri = printer_uri(server, port, queue)
    payload = encode_print_job(
        printer_uri=uri,
        pdf=pdf,
        title=title,
        media=media,
        request_id=request_id,
    )
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            response = await client.post(
                http_printer_url(server, port, queue),
                content=payload,
                headers={"Content-Type": "application/ipp"},
            )
    except httpx.HTTPError as error:
        raise CupsError(f"could not reach CUPS: {error}") from error
    if response.status_code >= 400:
        raise CupsError(f"CUPS HTTP {response.status_code}")
    job_id = parse_cups_job_id(response.content, str(request_id))
    return f"{queue}-{job_id}"
