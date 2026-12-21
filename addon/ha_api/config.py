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

    def printers(self) -> list[dict]:
        data = json.loads(self.ha_printers_json or "[]")
        if not isinstance(data, list):
            raise ValueError("HA_PRINTERS_JSON must be a JSON array")
        return data


@lru_cache
def get_settings() -> Settings:
    return Settings()
