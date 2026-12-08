from agent_framework import tool
from pydantic import BaseModel

from due_diligence.config import Settings
from due_diligence.llm import FoundryAdapter, FoundryRecommendation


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
        foundry_project_endpoint="https://example.test/project",
        model_deployment_name="model",
    )
    adapter = FoundryAdapter(settings)
    monkeypatch.setattr(adapter, "_create_agent", lambda _instructions: FakeAgent())

    result = await adapter.structured("question", Structured, instructions="be factual")

    assert result == Structured(answer="grounded")


async def test_foundry_review_constructs_child_agent_as_tool(monkeypatch) -> None:
    instances = []

    class FakeAgent:
        def __init__(self, *, client, name, instructions, tools):
            self.client = client
            self.name = name
            self.instructions = instructions
            self.tools = tools
            self.used_as_tool = False
            instances.append(self)

        def as_tool(self, **kwargs):
            self.used_as_tool = True
            return {"agent-tool": kwargs}

        async def run(self, prompt, *, options):
            assert prompt
            assert options == {"response_format": FoundryRecommendation}
            return type(
                "HubResponse",
                (),
                {
                    "value": {
                        "recommendation": "proceed-with-conditions",
                        "rationale": "Grounded.",
                    }
                },
            )()

    adapter = FoundryAdapter(
        Settings(foundry_project_endpoint="endpoint", model_deployment_name="model")
    )
    monkeypatch.setattr(adapter, "_client", lambda: (object(), (FakeAgent, tool)))

    result = await adapter.review_report('{"contract_version":"report/1"}')

    assert result.recommendation == "proceed-with-conditions"
    assert len(instances) == 2
    assert instances[0].used_as_tool
    assert instances[1].tools == [
        {"agent-tool": {
            "name": "report_reviewer",
            "description": "Review the raw due-diligence report as a delegated agent tool.",
        }}
    ]
