# Due diligence multi-agent orchestration

A Python 3.11 reference implementation for due diligence on a GitHub repository. The
design keeps data flow contract-first: specialists never call one another, suborchestrators
return one validated Pydantic aggregate, and the top orchestrator sees only those aggregates.
Specialists run concurrently and failures become reportable partial results rather than
aborting unrelated work.

```mermaid
flowchart TD
    CLI[Typer / Rich CLI] --> TOP[TopOrchestrator]
    TOP -->|RepositoryRef contract| CODE[CodeAnalysisOrchestrator]
    TOP -->|RepositoryRef contract| RISK[RiskOrchestrator]
    CODE --> DEP[DependencyAgent]
    CODE --> DOC[DocumentationAgent]
    CODE --> MAINT[MaintenanceAgent]
    RISK --> SEC[SecurityAgent]
    RISK --> LIC[LicenseAgent]
    DEP & DOC & MAINT & SEC & LIC --> GH[Bounded httpx GitHub client]
    CODE -->|CodeAnalysis contract| TOP
    RISK -->|RiskAnalysis contract| TOP
    TOP --> RW[ReportWriter]
    RW --> REPORT[Deterministic Report contract]
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
```

A `GITHUB_TOKEN` is optional for public repositories but strongly recommended because
authenticated REST limits are higher. To enable `FoundryAdapter`, sign in with one of the
sources supported by `DefaultAzureCredential` and set:

```dotenv
FOUNDRY_PROJECT_ENDPOINT=https://RESOURCE.services.ai.azure.com/api/projects/PROJECT
FOUNDRY_MODEL=MODEL_DEPLOYMENT
```

The Agent Framework package is imported lazily, so analysis, imports, and tests require
neither Azure credentials nor an LLM. The default report writer is deterministic.

## Run

```bash
due-diligence analyze octocat Hello-World
due-diligence analyze octocat Hello-World --output report.md
due-diligence analyze octocat Hello-World --json
```

The client applies concurrency, total-request, timeout, response-size, pagination, ETag
cache, and cache-TTL limits from `.env`. Primary and secondary rate-limit exceptions state
what kind of limit was reached and the supported retry delay.

## Contracts and extensibility

Every model in `contracts.py` forbids extra fields and carries an explicit version. A
coordinator converts each specialist response to its declared model and preserves individual
failures in `failures`. To add a specialist:

1. Define one narrow, versioned Pydantic contract.
2. Implement an agent with `name` and `async run(RepositoryRef)`.
3. Register and map it in the relevant suborchestrator in parallel.

`LicenseAgent` is an example of this extension point. The top orchestrator does not need to
change for ordinary specialists; it receives only `CodeAnalysis` and `RiskAnalysis` and
passes them to the writer.

## Safety and tracing

Downloaded text is constrained by response and candidate-size limits and scanned locally for
common credential shapes. Secret values are never included in findings or reports; only file
paths are retained. Enable OpenTelemetry console spans with `TRACING_ENABLED=true`.

## Test

```bash
pytest
ruff check .
```

Tests use mocked HTTP transports and local fakes only: they make no GitHub, Foundry, or other
network requests.
