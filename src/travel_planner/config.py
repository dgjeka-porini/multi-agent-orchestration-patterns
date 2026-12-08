"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for Microsoft Foundry and optional telemetry."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    foundry_project_endpoint: str = Field(
        ...,
        validation_alias=AliasChoices(
            "FOUNDRY_PROJECT_ENDPOINT", "foundry_project_endpoint"
        ),
    )
    model_deployment_name: str = Field(
        ...,
        validation_alias=AliasChoices(
            "MODEL_DEPLOYMENT_NAME", "model_deployment_name"
        ),
    )
    application_insights_connection_string: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "APPLICATIONINSIGHTS_CONNECTION_STRING",
            "application_insights_connection_string",
        ),
    )
    spoke_timeout_seconds: float = Field(default=20.0, gt=0)
    max_budget_retries: int = Field(default=2, ge=0, le=2)


@lru_cache
def get_settings() -> Settings:
    """Return cached settings from the current environment."""
    return Settings()

