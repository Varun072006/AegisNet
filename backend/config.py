"""AegisNet configuration — loads from .env file."""

from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Local Model
    ollama_base_url: str = "http://localhost:11434"

    # Cloud providers (optional)
    openai_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None

    # Routing
    default_routing_strategy: str = "auto"
    default_model: str = "local/llama3"

    # Database / cache
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/aegisnet"
    redis_url: str = "redis://localhost:6379/0"
    # Dev convenience only: create tables on startup instead of running `alembic upgrade head`.
    auto_create_tables: bool = False

    # Security
    # Optional: if set and no keys exist yet, this value becomes the first admin key.
    # If unset, a random admin key is generated on first start and printed once.
    admin_api_key: Optional[str] = None
    # Comma-separated list of browser origins allowed to call the API.
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost:100"
    # Audit logs store redacted prompts/responses unless this is enabled.
    log_raw_content: bool = False

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("openai_api_key", "gemini_api_key", "admin_api_key", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        return v or None

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
