"""Foundry judge with Microsoft Learn MCP retrieval."""

from agent_framework import Agent, MCPStreamableHTTPTool
from agent_framework.foundry import FoundryChatClient
from azure.identity import DefaultAzureCredential

from ..config import Settings
from ..models import JudgeVerdict

LEARN_MCP_URL = "https://learn.microsoft.com/api/mcp"
JUDGE_INSTRUCTIONS = """You are a strict Azure Bicep review judge.
Use the Microsoft Learn MCP tools to verify every recommendation. Evaluate
managed identity over keys, Key Vault RBAC, HTTPS only, minimum TLS 1.2,
resource naming, tags, and the requested architecture. Return a score from
1 to 10, pass only at 8 or better with no blocking issue, and cite Learn URLs."""


class JudgeAgent:
    """Run best-practice review against Microsoft Learn."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def judge(self, request: str, code: str) -> JudgeVerdict:
        """Return a structured verdict for generated Bicep."""
        credential = DefaultAzureCredential()
        try:
            async with FoundryChatClient(
                project_endpoint=self.settings.foundry_project_endpoint,
                model=self.settings.judge_deployment,
                credential=credential,
            ) as client:
                async with (
                    Agent(client=client, instructions=JUDGE_INSTRUCTIONS) as agent,
                    MCPStreamableHTTPTool(name="Microsoft Learn MCP", url=LEARN_MCP_URL) as tool,
                ):
                    response = await agent.run(
                        f"Request:\n{request}\n\nBicep:\n{code}",
                        tools=tool,
                        options={"response_format": JudgeVerdict},
                    )
                    if not isinstance(response.value, JudgeVerdict):
                        raise RuntimeError("Judge returned no structured verdict.")
                    return response.value
        finally:
            credential.close()

