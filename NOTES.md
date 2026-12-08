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

References:

- <https://learn.microsoft.com/en-us/agent-framework/agents/structured-outputs>
- <https://learn.microsoft.com/en-us/agent-framework/get-started/your-first-agent>

## GitHub REST (checked 2026-12-08)

GitHub documents REST API version `2022-11-28`; the client sends
`X-GitHub-Api-Version: 2022-11-28` and the recommended JSON Accept header. Primary limit
exhaustion is a 403/429 with `X-RateLimit-Remaining: 0`; clients should wait until the UTC
epoch in `X-RateLimit-Reset`. For a secondary limit, `Retry-After` takes precedence. If no
such header exists, GitHub recommends at least one minute, then increasing waits on
continued failures. Exceptions expose the classified limit and computed wait rather than
silently sleeping or pretending that the request succeeded.

`If-None-Match` and `ETag` provide conditional caching. A 304 reuses the existing in-memory
payload and refreshes its TTL.

References:

- <https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api>
- <https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api>
- <https://docs.github.com/en/rest/about-the-rest-api/api-versions>
