from pydantic import BaseModel

from due_diligence.config import Settings
from due_diligence.llm import FoundryAdapter


class Structured(BaseModel):
    answer: str


class Response:
    def __init__(self) -> None:
        self.value = {"answer": "grounded"}


class FakeAgent:
    async def run(self, prompt, *, options):
        assert prompt == "question"
        assert options == {"response_format": Structured}
        return Response()


async def test_foundry_adapter_requests_and_validates_structured_output(monkeypatch) -> None:
    settings = Settings(
        foundry_project_endpoint="https://example.test/project", foundry_model="model"
    )
    adapter = FoundryAdapter(settings)
    monkeypatch.setattr(adapter, "_create_agent", lambda _instructions: FakeAgent())

    result = await adapter.structured("question", Structured, instructions="be factual")

    assert result == Structured(answer="grounded")
