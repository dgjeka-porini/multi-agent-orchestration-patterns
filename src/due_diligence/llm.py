from typing import TypeVar

from pydantic import BaseModel

from due_diligence.config import Settings

T = TypeVar("T", bound=BaseModel)


class FoundryConfigurationError(RuntimeError):
    pass


class FoundryAdapter:
    """Lazy Microsoft Agent Framework adapter, safe to import without Azure credentials."""

    def __init__(self, settings: Settings) -> None:
        self.project_endpoint = settings.foundry_project_endpoint
        self.model = settings.foundry_model
        self._agent = None

    async def structured(self, prompt: str, response_format: type[T], *, instructions: str) -> T:
        if not self.project_endpoint or not self.model:
            raise FoundryConfigurationError(
                "FOUNDRY_PROJECT_ENDPOINT and FOUNDRY_MODEL must be configured"
            )
        agent = self._create_agent(instructions)
        response = await agent.run(prompt, options={"response_format": response_format})
        if response.value is None:
            raise RuntimeError("Foundry agent did not return a structured value")
        return response_format.model_validate(response.value)

    def _create_agent(self, instructions: str):
        if self._agent is not None:
            return self._agent
        # Optional dependency is intentionally imported only when an LLM run is requested.
        from agent_framework import Agent, tool
        from agent_framework.foundry import FoundryChatClient
        from azure.identity.aio import DefaultAzureCredential

        if tool is None:  # pragma: no cover - retains the public framework tool import explicitly
            raise RuntimeError("Microsoft Agent Framework tool support is unavailable")
        client = FoundryChatClient(
            project_endpoint=self.project_endpoint,
            model=self.model,
            credential=DefaultAzureCredential(),
        )
        self._agent = Agent(client=client, instructions=instructions)
        return self._agent
