"""Validated environment settings; production rejects development secrets."""

from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Presidential Accountability System"
    env: str = "development"
    debug: bool = False
    auto_init_db: bool = True
    database_url: str = "sqlite:///./pas.db"

    jwt_secret: SecretStr = SecretStr("dev-only-secret-change-before-deployment")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=480, gt=0, le=1440)
    password_hash_rounds: int = Field(default=12, ge=4, le=16)
    vault_encryption_key: SecretStr = SecretStr("")
    webhook_secret: SecretStr = SecretStr("dev-webhook-secret")
    cors_origins: list[str] = Field(default_factory=list)

    # Meta WhatsApp Cloud API (docs/whatsapp-meta.md)
    whatsapp_verify_token: SecretStr = SecretStr("")
    whatsapp_app_secret: SecretStr = SecretStr("")
    whatsapp_access_token: SecretStr = SecretStr("")
    whatsapp_phone_number_id: str = ""
    whatsapp_business_number: str = ""
    whatsapp_graph_version: str = "v21.0"

    freshness_green_days: int = Field(default=2, ge=1)
    freshness_grey_days: int = Field(default=14, ge=2)
    verification_timeout_days: int = Field(default=14, ge=1)
    first_response_sla_hours: int = Field(default=24, ge=1)
    resolution_sla_days_normal: int = Field(default=7, ge=1)
    resolution_sla_days_high: int = Field(default=3, ge=1)
    resolution_sla_days_emergency: int = Field(default=1, ge=1)
    village_truth_required: bool = True
    money_work_gap_threshold: int = Field(default=50, ge=0, le=100)
    evidence_expiry_days: int = Field(default=180, ge=1)
    silent_area_days: int = Field(default=7, ge=1)
    subsidy_gap_alert_pct: int = Field(default=20, ge=0, le=100)
    asset_report_threshold: int = Field(default=3, ge=1)

    # Emergency Fast Call: no number is provisioned until an authority confirms it.
    kidnapping_emergency_number: str = ""
    emergency_cancel_window_seconds: int = Field(default=20, ge=0, le=120)
    emergency_duplicate_window_seconds: int = Field(default=120, ge=1, le=3600)
    emergency_rate_limit_count: int = Field(default=8, ge=1, le=100)
    emergency_rate_limit_window_seconds: int = Field(default=600, ge=1, le=86400)
    emergency_acknowledgement_timeout_seconds: int = Field(default=120, ge=1, le=3600)

    @model_validator(mode="after")
    def validate_environment(self):
        if self.freshness_grey_days <= self.freshness_green_days:
            raise ValueError("freshness_grey_days must exceed freshness_green_days")
        number = self.kidnapping_emergency_number.strip()
        if number and not number.replace("+", "").replace(" ", "").replace("-", "").isdigit():
            raise ValueError("PAS_KIDNAPPING_EMERGENCY_NUMBER must contain a valid dialable number")
        if self.env.lower() == "production":
            forbidden = {"dev-only-secret-change-before-deployment", "change-me", "", "dev-webhook-secret"}
            if self.webhook_secret.get_secret_value() in forbidden:
                raise ValueError("WEBHOOK_SECRET must be set in production")
            if self.jwt_secret.get_secret_value() in forbidden:
                raise ValueError("JWT_SECRET must be set to a unique production secret")
            if self.vault_encryption_key.get_secret_value() in forbidden:
                raise ValueError("VAULT_ENCRYPTION_KEY is required in production")
            if self.whatsapp_access_token.get_secret_value() and not (
                self.whatsapp_app_secret.get_secret_value() and self.whatsapp_verify_token.get_secret_value()
            ):
                raise ValueError("WHATSAPP_APP_SECRET and WHATSAPP_VERIFY_TOKEN are required when WhatsApp is enabled")
            if self.debug or self.auto_init_db:
                raise ValueError("Production requires DEBUG=false and AUTO_INIT_DB=false")
            if "sqlite" in self.database_url.lower():
                raise ValueError("Production requires PostgreSQL, not SQLite")
            if not self.cors_origins or "*" in self.cors_origins:
                raise ValueError("Production CORS origins must be explicit; wildcard is forbidden")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
