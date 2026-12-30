import json
import os
from pathlib import Path

options = json.loads(Path("/data/options.json").read_text())
for name in (
    "ha_api_key",
    "ha_mode",
    "ha_printers_json",
    "ha_base_url",
    "ha_webhook_url",
    "ha_webhook_secret",
    "cups_server",
    "cups_queues_json",
    "pdf_render_secret",
    "gotenberg_url",
    "live_sources_json",
    "fan_temp_limits_json",
):
    value = options.get(name, "")
    if name == "gotenberg_url":
        value = value or "http://127.0.0.1:3000"
    os.environ[name.upper()] = str(value)
if options.get("cups_port") is not None:
    os.environ["CUPS_PORT"] = str(options.get("cups_port"))
docs = options.get("ha_enable_docs", True)
os.environ["HA_ENABLE_DOCS"] = "true" if docs in (True, "true", "True", 1, "1") else "false"
os.environ["LIVE_WEBSOCKET_FALLBACK"] = "true" if options.get("live_websocket_fallback", True) else "false"
os.environ["HA_TOKEN"] = os.environ["SUPERVISOR_TOKEN"]
os.execvp("uvicorn", [
    "uvicorn", "ha_api.main:app", "--host", "0.0.0.0", "--port", "8010",
    # Browsers only send short text, and video does not compress further.
    "--ws-max-size", "65536", "--ws-per-message-deflate", "false",
])
