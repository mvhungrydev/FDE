"""Configuration from environment variables, validated at start-up."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting comes from a GATEWAY_* environment variable (or a .env file)."""

    model_config = SettingsConfigDict(env_prefix="GATEWAY_", env_file=".env", extra="ignore")

    api_keys: list[SecretStr]  # JSON list, e.g. GATEWAY_API_KEYS='["key-one","key-two"]'
    crm_base_url: str = "http://127.0.0.1:8765"
    crm_client_id: str = "demo"
    crm_client_secret: SecretStr = SecretStr("s3cret")
    nws_base_url: str = "https://api.weather.gov"
    nws_user_agent: str = "(fde-gateway, you@example.com)"
    customer_cache_seconds: float = 60.0
    breaker_failures: int = 3
    breaker_reset_seconds: float = 30.0
