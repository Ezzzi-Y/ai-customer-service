from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "AI Ticket Workbench"
    log_level: str = "INFO"
    database_url: str = Field(
        default="sqlite:///./ai_customer_service.sqlite3",
        description="SQLAlchemy database URL. SQLite is used for local demo runs.",
    )
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-4.1-mini"
    openai_temperature: float = 0

    @field_validator("openai_api_key", "openai_base_url", mode="before")
    @classmethod
    def empty_string_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("openai_model", mode="before")
    @classmethod
    def default_model_when_empty(cls, value: str | None) -> str:
        if isinstance(value, str) and value.strip():
            return value
        return "gpt-4.1-mini"

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: str | None) -> str:
        if isinstance(value, str) and value.strip():
            return value.upper()
        return "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
