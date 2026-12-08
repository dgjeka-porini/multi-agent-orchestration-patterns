"""Application configuration loaded from the environment."""

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    """Settings for Foundry-backed agents and supervision."""

    model_config = ConfigDict(extra="ignore")

    foundry_project_endpoint: str = Field(validation_alias="FOUNDRY_PROJECT_ENDPOINT")
    model_deployment_name: str = Field(validation_alias="MODEL_DEPLOYMENT_NAME")
    judge_model_deployment_name: str | None = Field(
        default=None, validation_alias="JUDGE_MODEL_DEPLOYMENT_NAME"
    )
    max_attempts: int = Field(default=3, ge=1, validation_alias="MAX_ATTEMPTS")

    @property
    def judge_deployment(self) -> str:
        """Return the judge deployment, falling back to the maker deployment."""
        return self.judge_model_deployment_name or self.model_deployment_name


@lru_cache
def get_settings() -> Settings:
    """Load settings from `.env` and the process environment."""
    load_dotenv()
    return Settings.model_validate(dict(os.environ))
