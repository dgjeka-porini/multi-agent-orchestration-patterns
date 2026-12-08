# Official API findings

## Microsoft Agent Framework (checked 2026-12-08)

Microsoft Learn's Python structured-output guidance shows runtime options in the form
`await agent.run(query, options={"response_format": Model})` and reading the parsed Pydantic
object from `response.value`. This implementation intentionally mirrors that API in
`FoundryAdapter`. The current Foundry guidance constructs:

```python
FoundryChatClient(
    project_endpoint=...,
    model=...,
    credential=DefaultAzureCredential(),
)
```

Agent Framework imports (`Agent` and `tool`) and `FoundryChatClient` are lazy imports. Thus
normal package use and unit tests can run without optional cloud authentication.

Verified installed package/import names for this implementation were:

- distribution: `agent-framework-foundry`
- `from agent_framework import Agent, tool`
- `from agent_framework.foundry import FoundryChatClient`
- `from azure.identity.aio import DefaultAzureCredential`

Verification caveat: a live fetch of Microsoft Learn was unavailable during implementation,
so the checked facts came from search snippets plus the locally installed package
introspection. The `Agent.as_tool()` signature, especially `name`, `description`, and
argument naming, has shown version drift risk; recheck it against both the installed
`agent-framework` version and current Learn documentation before a major upgrade.

Dependency age detection is deliberately offline and heuristic: `==x.y.z`, `===x.y.z`,
or npm/go `@v?x.y.z` is pinned; ranges or bare names are unpinned. Major 0 and 1
declarations with an explicit lower bound/range are called "obviously old." This is not an
advisory or vulnerability assessment and can flag intentionally stable packages.

The optional CLI path uses an `@tool` function for grounded report facts and exposes a
reviewer through `Agent.as_tool()`, matching the framework's agent-as-tool API. A parent
Foundry hub delegates review to that child and requests a structured result.

References:

- <https://learn.microsoft.com/en-us/agent-framework/agents/structured-outputs>
- <https://learn.microsoft.com/en-us/agent-framework/get-started/your-first-agent>
- <https://learn.microsoft.com/en-us/agent-framework/user-guide/agents/agent-tools>

## GitHub REST (checked 2026-12-08)

GitHub documents REST API version `2022-11-28`; the client sends
`X-GitHub-Api-Version: 2022-11-28` and the recommended JSON Accept header. Primary limit
exhaustion is a 403/429 with `X-RateLimit-Remaining: 0`; clients should wait until the UTC
epoch in `X-RateLimit-Reset`. For a secondary limit, `Retry-After` takes precedence. If no
such header exists, GitHub recommends at least one minute, then increasing waits on
continued failures. Exceptions expose the classified limit and computed wait rather than
silently sleeping or pretending that the request succeeded.

`If-None-Match` and `ETag` provide conditional caching. A 304 reuses the persisted payload
and refreshes its TTL. Cache entries live in a configurable project-local directory.

References:

- <https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api>
- <https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api>
- <https://docs.github.com/en/rest/about-the-rest-api/api-versions>
