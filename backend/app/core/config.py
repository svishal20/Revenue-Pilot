"""
Application configuration.

All secrets and environment-dependent values are read from environment
variables (or a local .env file in development) via pydantic-settings.
Nothing here is hardcoded, and this module must never be imported by
frontend code or logged in full (see core/logging.py for redaction).
"""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolved relative to this file (backend/app/core/config.py -> backend/.env),
# not the process's current working directory. pydantic-settings treats a
# relative `env_file` as relative to the cwd at instantiation time, which
# silently fails to load backend/.env (falling back to in-code defaults)
# whenever uvicorn/pytest/alembic is launched from a directory other than
# `backend/` -- e.g. from the repo root or an IDE run configuration.
_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    APP_NAME: str = "RevenuePilot"
    ENVIRONMENT: Literal["local", "test", "staging", "production"] = "local"
    DEMO_MODE: bool = True

    # --- Database ---
    DATABASE_URL: str = "postgresql+psycopg2://revenuepilot:revenuepilot_dev_pw@localhost:5432/revenuepilot"
    TEST_DATABASE_URL: str = "postgresql+psycopg2://revenuepilot:revenuepilot_dev_pw@localhost:5432/revenuepilot_test"

    # --- Auth ---
    JWT_SECRET: str = Field(default="CHANGE_ME_IN_ENV", repr=False)
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # --- CORS ---
    FRONTEND_URL: str = "http://localhost:58204"

    # --- AI provider (OpenAI) ---
    AI_API_KEY: str = Field(default="", repr=False)
    AI_MODEL: str = "gpt-5.6"

    # --- Razorpay (test mode) ---
    RAZORPAY_KEY_ID: str = Field(default="", repr=False)
    RAZORPAY_KEY_SECRET: str = Field(default="", repr=False)
    RAZORPAY_WEBHOOK_SECRET: str = Field(default="", repr=False)
    RAZORPAY_API_BASE_URL: str = "https://api.razorpay.com/v1"

    @property
    def secrets_configured(self) -> dict[str, bool]:
        """Non-sensitive boolean view of which secrets are set — safe to log/return."""
        return {
            "ai_api_key": bool(self.AI_API_KEY),
            "razorpay_key_id": bool(self.RAZORPAY_KEY_ID),
            "razorpay_key_secret": bool(self.RAZORPAY_KEY_SECRET),
            "razorpay_webhook_secret": bool(self.RAZORPAY_WEBHOOK_SECRET),
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
