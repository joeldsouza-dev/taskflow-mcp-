"""Application settings loaded from environment variables or an optional .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    mcp_public_url: AnyHttpUrl
    oidc_issuer: str
    oidc_jwks_url: AnyHttpUrl
    oidc_audience: Annotated[list[str], NoDecode]
    oidc_allowed_tenant: str | None = None
    oidc_leeway_seconds: int = 30
    database_path: Path = Path("./taskflow.db")
    log_level: str = "INFO"
    otel_service_name: str = "taskflow-mcp"
    otel_exporter_otlp_endpoint: str | None = None

    @field_validator("oidc_audience", mode="before")
    @classmethod
    def parse_audience(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("oidc_allowed_tenant", mode="before")
    @classmethod
    def parse_optional_tenant(cls, value: str | None) -> str | None:
        return value or None


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
