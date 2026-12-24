"""Environment-backed API settings."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    database_url: str = "postgresql+psycopg://rca_app:change-me@localhost:5432/rca_app"
    redis_url: str = "redis://localhost:6379/0"
    max_tool_calls: int = Field(default=10, ge=1, le=10)
    llm_provider: str = "anthropic"
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str | None = None
    api_read_token: SecretStr | None = None
    api_ingest_token: SecretStr | None = None
    api_operator_token: SecretStr | None = None
    prometheus_url: str | None = None
    prometheus_read_token: SecretStr | None = None
    loki_url: str | None = None
    loki_read_token: SecretStr | None = None
    mcp_endpoint: str | None = None
    mcp_bearer_token: SecretStr | None = None
    mcp_traces_tool: str | None = None
    mcp_deployments_tool: str | None = None

    @model_validator(mode="after")
    def validate_api_credentials(self) -> "Settings":
        if self.app_env.casefold() in {"production", "prod"} and (
            self.api_operator_token is None or not self.api_operator_token.get_secret_value().strip()
        ):
            raise ValueError("API_OPERATOR_TOKEN is required in production")
        tokens = [
            token.get_secret_value()
            for token in (self.api_read_token, self.api_ingest_token, self.api_operator_token)
            if token is not None and token.get_secret_value()
        ]
        if len(tokens) != len(set(tokens)):
            raise ValueError("API role tokens must be distinct")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
