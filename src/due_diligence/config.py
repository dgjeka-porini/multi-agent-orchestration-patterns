from functools import lru_cache

from pydantic import AliasChoices, Field, PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    github_token: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("GITHUB_TOKEN", "github_token")
    )
    github_api_url: str = "https://api.github.com"
    github_timeout_seconds: float = Field(default=15.0, gt=0)
    github_max_concurrent_requests: PositiveInt = 6
    github_max_requests: PositiveInt = 100
    github_cache_ttl_seconds: float = Field(default=300.0, ge=0)
    github_max_response_bytes: PositiveInt = 10_000_000
    foundry_project_endpoint: str | None = Field(
        default=None,
        validation_alias=AliasChoices("FOUNDRY_PROJECT_ENDPOINT", "foundry_project_endpoint"),
    )
    foundry_model: str | None = Field(
        default=None, validation_alias=AliasChoices("FOUNDRY_MODEL", "foundry_model")
    )
    tracing_enabled: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
