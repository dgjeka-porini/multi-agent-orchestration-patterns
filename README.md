# Multi-agent orchestration patterns

Three Python 3.11+ examples showing how to coordinate specialized agents with
[Microsoft Agent Framework](https://github.com/microsoft/agent-framework) and
models hosted in Microsoft Foundry:

| Example | Pattern | Use case |
| --- | --- | --- |
| [`hub-and-spoke/`](hub-and-spoke) | Hub-and-spoke | Travel planning with weather, activities, and budget agents |
| [`hierarchical/`](hierarchical) | Hierarchical orchestration | GitHub repository due diligence with isolated specialists |
| [`supervisor/`](supervisor) | Supervised maker-checker | Iterative Bicep generation and validation |

The examples have different goals but share typed contracts, bounded tools,
timeouts or execution limits, explicitly handled partial results, and tests
without real network calls.

## Which pattern should you choose?

### Hub-and-spoke

A central coordinator sends work to multiple specialized agents and synthesizes
their results. This pattern fits workflows where specialists are independent and
the coordinator must retain control of the overall flow.

```mermaid
flowchart LR
    HUB[TripOrchestrator] --> W[WeatherAgent]
    HUB --> A[ActivitiesAgent]
    HUB --> B[BudgetAgent]
    W & A & B --> HUB
    HUB --> PLAN[Final itinerary]
```

The travel planner uses:

- Open-Meteo for forecasts or climate estimates without an API key;
- local, reviewable cost profiles for budgeting;
- parallel execution with timeouts;
- at most two automatic attempts to bring a trip within budget;
- tracing for calls, parallel groups, fallbacks, and tokens.

### Hierarchical

Multi-level coordination hides specialist details from the upper level. Each
sub-orchestrator returns an aggregate contract, making branch boundaries explicit
and limiting the impact of failures.

```mermaid
flowchart TD
    TOP[TopOrchestrator] --> CODE[CodeAnalysisOrchestrator]
    TOP --> RISK[RiskOrchestrator]
    CODE --> S[StructureAgent]
    CODE --> D[DependencyAgent]
    CODE --> DOC[DocsAgent]
    RISK --> SEC[SecurityAgent]
    RISK --> M[MaintenanceAgent]
    RISK --> L[LicenseAgent]
    CODE -->|CodeReport| TOP
    RISK -->|RiskReport| TOP
    TOP --> REPORT[ReportWriter]
```

The due-diligence example uses versioned Pydantic contracts, a GitHub client with
caching and request budgets, `complete` or `partial` results, and deterministic
scoring. Foundry integration is optional; the standard path does not make LLM
calls.

### Supervised maker-checker

A maker produces the artifact, a deterministic supervisor applies checks, and an
LLM checker evaluates the solution. The supervisor handles bounded retries,
structured feedback, and escalation to a person.

```mermaid
flowchart LR
    M[Maker] --> G[Rule gate]
    G -->|fails| R{Attempts left?}
    G -->|passes| J[Judge]
    J -->|passes| O[Approved output]
    J -->|fails| R
    R -->|yes| F[Targeted feedback]
    F --> M
    R -->|no| H[Human escalation]
```

The maker-checker generates Bicep but never deploys Azure resources.
Deterministic checks run before the judge to reduce cost and latency.

## Requirements

- Python 3.11 or newer;
- access to a Microsoft Foundry project and model deployment for the
  hub-and-spoke and maker-checker examples; Foundry is optional for due diligence;
- `DefaultAzureCredential` configured, for example with `az login`;
- Azure CLI with Bicep only for the `supervisor` example;
- an optional `GITHUB_TOKEN` for public repository due diligence.

The dependencies for the three examples are installed separately. Each project
uses its own virtual environment.

## Quick start

Run each block from the repository root.

### 1. Hub-and-spoke

The root project configures the travel planner located in `hub-and-spoke/`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Set `FOUNDRY_PROJECT_ENDPOINT` and `MODEL_DEPLOYMENT_NAME` in `.env`, authenticate
with `az login`, and then run:

```powershell
travel-planner plan "Trip to Madrid from September 18 to 21, departing from Milan, budget 700 euros" -v
```

The result is printed as Markdown. Use `--output path/file.md` to save it.

### 2. Hierarchical

```powershell
Set-Location hierarchical
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m due_diligence analyze octocat/Hello-World -v --json
```

The Markdown report is written to `reports/`; `--json` also saves the versioned
contracts. `GITHUB_TOKEN` is optional for public repositories. Add `--foundry`
only when you want to enable the LLM review.

### 3. Supervised maker-checker

```powershell
Set-Location supervisor
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
az bicep install
python -m bicep_supervisor generate "Private storage account"
```

For offline development without the judge:

```powershell
python -m bicep_supervisor validate samples/hardcoded-secret.bicep --skip-judge
```

## Structure

```text
.
├── hub-and-spoke/
│   ├── data/
│   └── src/travel_planner/
├── hierarchical/
│   ├── NOTES.md
│   ├── README.md
│   └── src/due_diligence/
├── supervisor/
│   ├── NOTES.md
│   ├── README.md
│   ├── samples/
│   └── src/bicep_supervisor/
└── pyproject.toml
```

The [`hierarchical pattern README`](hierarchical/README.md) describes contracts,
scoring, limits, and caching. The [`maker-checker README`](supervisor/README.md)
documents decisions, retries, logs, and Bicep gates.

## Test and lint

Run these commands from the relevant project directory:

```powershell
pytest
ruff check .
```

Tests use fakes, mocks, or local data: they do not send requests to Foundry, GitHub,
or Open-Meteo. The supervisor test path does not require the Bicep compiler.
