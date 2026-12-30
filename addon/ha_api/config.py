from functools import lru_cache
import json

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ha_api_key: str = ""
    ha_mode: str = "live"
    ha_base_url: str = "http://homeassistant.local:8123"
    ha_token: str = ""
    ha_enable_docs: bool = False
    ha_printers_json: str = "[]"
    ha_timeout_seconds: float = 5.0
    ha_webhook_url: str = ""
    ha_webhook_secret: str = ""
    ha_watch_interval_seconds: float = 3.0
    fan_temp_limits_json: str = ""
    fan_alarm_delay_seconds: float = 60.0
    cups_server: str = "127.0.0.1"
    cups_port: int = 631
    cups_timeout_seconds: float = 30.0
    cups_queues_json: str = '["FlashLabel_Y486BT","Canon_E4570_A5"]'
    pdf_render_secret: str = ""
    gotenberg_url: str = "http://127.0.0.1:3000"
    gotenberg_timeout_seconds: float = 45.0

    live_sources_json: str = ""
    live_websocket_fallback: bool = True
    go2rtc_binary: str = "go2rtc"

    def printers(self) -> list[dict]:
        data = json.loads(self.ha_printers_json or "[]")
        if not isinstance(data, list):
            raise ValueError("HA_PRINTERS_JSON must be a JSON array")
        return data

    def cups_queues(self) -> set[str]:
        data = json.loads(self.cups_queues_json or "[]")
        if not isinstance(data, list) or not all(isinstance(item, str) and item for item in data):
            raise ValueError("CUPS_QUEUES_JSON must be a JSON array of queue names")
        return set(data)


@lru_cache
def get_settings() -> Settings:
    return Settings()
