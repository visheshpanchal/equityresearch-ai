"""Application settings loaded from environment / `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Self

from pydantic import SecretStr, model_validator, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT_DIR = PACKAGE_DIR.parent


class Settings(BaseSettings):
    """Runtime configuration. Every field maps to an upper-case env var."""

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        extra="ignore",
    )

    app_env: str = "local"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+asyncpg://equity:equity@localhost:5432/equityresearch"
    )

    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "equity_documents"

    llm_provider: str = "openrouter"
    llm_model: str = "deepseek-v4-flash"
    llm_api_key: SecretStr | None = None
    llm_temperature: float = 0.0

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384

    market_data_provider: str = "yfinance"
    web_search_provider: str = "tavily"
    tavily_api_key: SecretStr | None = None

    prompts_dir: Path = PACKAGE_DIR / "prompts" / "templates"
    data_dir: Path = ROOT_DIR / "data"
    evals_dir: Path = ROOT_DIR / "evals"

    # Langfuse config
    tracing: bool = False
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_callback_url: str | None = None

    @model_validator(mode="after")
    def validate_langfuse(self, value: Any) -> Self:
        if self.tracing:
            if self.langfuse_public_key is None or self.langfuse_secret_key is None \
                or self.langfuse_callback_url is None:
                raise ValidationError(f"Required {self.langfuse_public_key} and {self.langfuse_secret_key} are not set")

        return self

@lru_cache
def get_settings() -> Settings:
    """Returns the cached settings instance."""
    return Settings()
