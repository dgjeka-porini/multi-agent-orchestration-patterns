import pytest

from due_diligence.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        github_api_url="https://api.github.test",
        github_cache_ttl_seconds=60,
        github_max_requests=20,
    )
