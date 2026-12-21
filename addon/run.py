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
):
    os.environ[name.upper()] = str(options.get(name, ""))
docs = options.get("ha_enable_docs", True)
os.environ["HA_ENABLE_DOCS"] = "true" if docs in (True, "true", "True", 1, "1") else "false"
os.environ["HA_TOKEN"] = os.environ["SUPERVISOR_TOKEN"]
os.execvp("uvicorn", ["uvicorn", "ha_api.main:app", "--host", "0.0.0.0", "--port", "8010"])
