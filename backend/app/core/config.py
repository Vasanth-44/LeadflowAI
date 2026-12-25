from pathlib import Path
import json
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from backend/.env and environment variables."""

    app_name: str = "LEADFLOW AI"
    app_description: str = "AI-powered lead management and automation platform"
    app_version: str = "0.1.0"
    debug: bool = Field(default=False, alias="DEBUG")

    cors_origins: list[str] = Field(
        default=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        alias="CORS_ORIGINS",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    db_user: str = Field(..., alias="DB_USER", min_length=1)
    db_password: SecretStr = Field(..., alias="DB_PASSWORD", min_length=1)
    db_host: str = Field(default="127.0.0.1", alias="DB_HOST")
    db_port: int = Field(default=5432, alias="DB_PORT", ge=1, le=65535)
    db_name: str = Field(default="leadflow", alias="DB_NAME", min_length=1)
    gemini_api_key: SecretStr | None = Field(
        default=None,
        alias="GEMINI_API_KEY",
    )
    gemini_model: str = Field(
        default="gemini-3.8-flash",
        alias="GEMINI_MODEL",
    )
    intake_webhook_secret: SecretStr | None = Field(
        default=None,
        alias="INTAKE_WEBHOOK_SECRET",
    )
    internal_service_secret: SecretStr | None = Field(
        default=None,
        alias="INTERNAL_SERVICE_SECRET",
    )
    credential_encryption_key: SecretStr | None = Field(
        default=None,
        alias="CREDENTIAL_ENCRYPTION_KEY",
    )
    public_rate_limit_per_minute: int = Field(
        default=30,
        alias="PUBLIC_RATE_LIMIT_PER_MINUTE",
        ge=1,
    )
    auth_rate_limit_per_minute: int = Field(
        default=12,
        alias="AUTH_RATE_LIMIT_PER_MINUTE",
        ge=1,
    )
    access_token_ttl_minutes: int = Field(
        default=30,
        alias="ACCESS_TOKEN_TTL_MINUTES",
        ge=5,
    )
    refresh_token_ttl_days: int = Field(
        default=14,
        alias="REFRESH_TOKEN_TTL_DAYS",
        ge=1,
    )
    cookie_secure: bool = Field(
        default=False,
        alias="COOKIE_SECURE",
    )
    cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax",
        alias="COOKIE_SAMESITE",
    )
    csrf_protection_enabled: bool = Field(
        default=True,
        alias="CSRF_PROTECTION_ENABLED",
    )
    smtp_host: str = Field(default="127.0.0.1", alias="SMTP_HOST")
    smtp_port: int = Field(default=1025, alias="SMTP_PORT", ge=1, le=65535)
    smtp_user: str = Field(default="", alias="SMTP_USER")
    smtp_password: SecretStr | None = Field(default=None, alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="no-reply@leadflow.local", alias="SMTP_FROM_EMAIL")
    app_public_url: str = Field(default="http://localhost:3000", alias="APP_PUBLIC_URL")

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )


def get_settings() -> Settings:
    """Load and validate application settings."""
    try:
        return Settings()  # type: ignore[call-arg]
    except Exception as exc:
        raise RuntimeError(
            "Database or application configuration is missing/invalid. "
            "Verify backend/.env contains DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, and DB_NAME."
        ) from exc


settings = get_settings()
