# Implementation notes

The package and API names were checked against `microsoft/agent-framework`
and Microsoft Learn documentation before implementation:

- `agent-framework-foundry` exposes `agent_framework.foundry.FoundryChatClient`.
- `DefaultAzureCredential` is passed as the `credential`; the project endpoint
  and model deployment are passed as `project_endpoint` and `model`.
- Structured output uses `Agent.run(..., options={"response_format": PydanticModel})`
  and reads the typed result from `AgentResponse.value`.
- Remote MCP uses `MCPStreamableHTTPTool(name=..., url=...)`; the tool is passed
  to `Agent.run(..., tools=...)`. The Learn endpoint is
  `https://learn.microsoft.com/api/mcp`.

Sources:

- https://github.com/microsoft/agent-framework
- https://learn.microsoft.com/en-us/agent-framework/agents/structured-outputs

Learn could not be rendered directly in the sandbox, so the structured-output
page was cross-checked against the repository's official Python sample. The
exact release containing the newest streamable MCP fix was not pinned; use a
current `agent-framework-foundry` release.

