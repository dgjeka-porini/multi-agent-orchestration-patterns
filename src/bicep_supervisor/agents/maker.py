"""Maker agent responsible for Bicep generation and focused repair."""

from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from azure.identity import DefaultAzureCredential

from ..config import Settings
from ..models import MakerOutput

MAKER_INSTRUCTIONS = """You generate deployable, secure Azure Bicep.
Return one complete main.bicep in the `bicep` field and, only when useful, a
main.bicepparam in `parameters`. Never include Markdown fences.
Prefer managed identity, Key Vault RBAC, HTTPS, TLS 1.2, parameterized
locations, explicit publicNetworkAccess, useful tags, and unique naming.
On repair requests, change ONLY the problems listed in the feedback."""


class MakerAgent:
    """Thin asynchronous wrapper around a Foundry Agent Framework agent."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def generate(
        self,
        request: str,
        *,
        previous_code: str | None = None,
        feedback: str | None = None,
    ) -> MakerOutput:
        """Generate initial Bicep or make a feedback-constrained repair."""
        credential = DefaultAzureCredential()
        prompt = f"User request: {request}"
        if previous_code is not None and feedback is not None:
            prompt += (
                "\n\nRepair only these reported problems; preserve unrelated code."
                f"\nFeedback:\n{feedback}\n\nPrevious code:\n{previous_code}"
            )
        try:
            async with FoundryChatClient(
                project_endpoint=self.settings.foundry_project_endpoint,
                model=self.settings.model_deployment_name,
                credential=credential,
            ) as client:
                async with Agent(client=client, instructions=MAKER_INSTRUCTIONS) as agent:
                    response = await agent.run(
                        prompt, options={"response_format": MakerOutput}
                    )
                    if not isinstance(response.value, MakerOutput):
                        raise RuntimeError("Maker returned no structured Bicep output.")
                    return response.value
        finally:
            credential.close()

