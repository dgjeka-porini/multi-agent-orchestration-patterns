from functools import lru_cache
from pathlib import Path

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
    github_cache_dir: Path = Field(default=Path(".cache/github"))
    github_max_response_bytes: PositiveInt = 10_000_000
    github_max_file_downloads: PositiveInt = Field(default=30, le=30)
    github_max_file_bytes: PositiveInt = Field(default=200_000, le=200_000)
    foundry_project_endpoint: str | None = Field(
        default=None,
        validation_alias=AliasChoices("FOUNDRY_PROJECT_ENDPOINT", "foundry_project_endpoint"),
    )
    model_deployment_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("MODEL_DEPLOYMENT_NAME", "model_deployment_name"),
    )
    tracing_enabled: bool = False
    applicationinsights_connection_string: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "APPLICATIONINSIGHTS_CONNECTION_STRING",
            "applicationinsights_connection_string",
        ),
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
