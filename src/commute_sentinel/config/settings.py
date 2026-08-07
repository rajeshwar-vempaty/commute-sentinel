from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://commute:commute@localhost:5432/commute_sentinel"
    redis_url: str = "redis://localhost:6379/0"

    api_511_key: str = ""
    api_511_base_url: str = "https://api.511.org"
    api_511_agencies: str = "RG"
    api_511_requests_per_hour: int = 60

    nws_base_url: str = "https://api.weather.gov"
    nws_user_agent: str = "CommuteSentinel/0.1"
    nws_contact_email: str = "dev@example.com"

    otp_base_url: str = "http://localhost:8080"
    otp_enabled: bool = False

    commute_default_timezone: str = "America/Los_Angeles"
    default_monitoring_window_minutes: int = 90
    default_notification_cooldown_minutes: int = 30

    alert_webhook_url: str = ""

    llm_provider: str = "template"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    mcp_transport: str = "stdio"
    mcp_host: str = "127.0.0.1"
    mcp_port: int = 8001

    admin_token: str = ""
    enable_manual_ingestion: bool = True
    raw_payload_retention_days: int = 7
    canonical_event_retention_days: int = 30
    assessment_retention_days: int = 180

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    @property
    def agency_list(self) -> tuple[str, ...]:
        return tuple(a.strip() for a in self.api_511_agencies.split(",") if a.strip())

    @property
    def nws_user_agent_header(self) -> str:
        return f"({self.nws_user_agent}, {self.nws_contact_email})"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
