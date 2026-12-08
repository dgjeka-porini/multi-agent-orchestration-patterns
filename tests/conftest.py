import shutil
from pathlib import Path

import pytest

from due_diligence.config import Settings


@pytest.fixture
def settings() -> Settings:
    value = Settings(
        github_api_url="https://api.github.test",
        github_cache_ttl_seconds=60,
        github_max_requests=20,
        github_cache_dir=Path(".test-cache/github"),
    )
    yield value
    shutil.rmtree(".test-cache", ignore_errors=True)
