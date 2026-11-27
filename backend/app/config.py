"""Application configuration loaded from environment variables (never from source code).

Secrets (database password, API keys, CRM token, unsubscribe signing key) are only read from
the environment or a git-ignored `.env` file.
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEMO_UNSUBSCRIBE_SECRET = "demo-unsubscribe-key-not-secret"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Sales Automation Platform"
    # demo: open access on localhost, mock CRM, deterministic drafts, synthetic data.
    # production: every /api route except health/meta/unsubscribe requires an API key with a role.
    app_mode: Literal["demo", "production"] = "demo"

    database_url: str = "postgresql+psycopg://sales:sales_local_dev@localhost:5433/sales"

    # Role-scoped API keys (production only). Operators import/score/draft/sync; reviewers approve.
    operator_api_key: SecretStr | None = None
    reviewer_api_key: SecretStr | None = None
    # Optional shared secret for the inbound lead webhook (header X-Webhook-Secret).
    webhook_secret: SecretStr | None = None
    # HMAC key for unsubscribe links. A fixed demo value is used only in demo mode.
    unsubscribe_secret: SecretStr = SecretStr(DEMO_UNSUBSCRIBE_SECRET)

    # Draft generator: "template" (deterministic, default) or "openai-compatible" (optional).
    draft_provider: Literal["template", "openai-compatible"] = "template"
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"
    ai_api_key: SecretStr | None = None
    ai_timeout_seconds: float = Field(default=20.0, gt=0, le=120)

    # CRM adapter: "mock" (in-database simulated CRM, default) or "hubspot" (optional, needs a token).
    crm_adapter: Literal["mock", "hubspot"] = "mock"
    hubspot_token: SecretStr | None = None
    hubspot_base_url: str = "https://api.hubapi.com"
    crm_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    crm_max_attempts: int = Field(default=3, ge=1, le=10)

    # Cost-per-lead assumptions (documented in docs/METRICS.md). Estimates, not invoices.
    monthly_tooling_cost: float = Field(default=300.0, ge=0)
    reviewer_hourly_cost: float = Field(default=45.0, ge=0)
    reviewer_minutes_per_draft: float = Field(default=3.0, ge=0)
    llm_cost_per_draft: float = Field(default=0.0, ge=0)
    follow_up_business_days: int = Field(default=3, ge=1, le=30)

    # Base URL used in unsubscribe links inside drafts.
    public_base_url: str = "http://localhost:8110"
    sample_data_dir: str = ""

    cors_origins: str = "http://localhost:5210,http://127.0.0.1:5210,http://localhost:8081"
    rate_limit_per_minute: int = Field(default=240, ge=1)
    max_request_bytes: int = Field(default=2_000_000, ge=1024)
    max_import_rows: int = Field(default=5000, ge=1)

    @model_validator(mode="after")
    def _check_secrets(self):
        if not self.unsubscribe_secret.get_secret_value().strip():
            self.unsubscribe_secret = SecretStr(DEMO_UNSUBSCRIBE_SECRET)
        if self.app_mode == "production" and (
                self.unsubscribe_secret.get_secret_value() == DEMO_UNSUBSCRIBE_SECRET or len(self.unsubscribe_secret.get_secret_value()) < 16):
            raise ValueError("UNSUBSCRIBE_SECRET must be set to a random value of at least 16 characters in production mode")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def ai_enabled(self) -> bool:
        return (
            self.draft_provider == "openai-compatible"
            and self.ai_api_key is not None
            and bool(self.ai_api_key.get_secret_value().strip())
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
