# Due diligence: hierarchical multi-agent orchestration

A Python 3.11 reference package for bounded GitHub due diligence. It is contract-first:
specialists never call one another; each sub-orchestrator returns exactly one versioned
aggregate (`CodeReport` or `RiskReport`); the top coordinator knows only those two
contracts and the report writer.

## Architecture: hierarchy, hub-and-spoke, and agents-as-tools

This project is **hierarchical orchestration**, not only a hub-and-spoke fan-out:

1. `TopOrchestrator` (the top level) gathers Code and Risk in parallel.
2. The Code branch gathers `StructureAgent`, `DependencyAgent`, and `DocsAgent`.
3. The Risk branch gathers `SecurityAgent`, `MaintenanceAgent`, and `LicenseAgent`.
4. Each branch emits `CodeReport` or `RiskReport` with `status`, `missing`, failures, and
   `AgentTrace`.
5. The writer performs deterministic aggregation, scoring, and recommendation.

A hub-and-spoke is the special case where one coordinator directly fans out to all workers.
Here the Code/Risk level is a meaningful isolation boundary: specialists and their
dependencies are invisible to the top coordinator, and one spoke's failure remains
partial at its branch.

```mermaid
flowchart TD
    CLI[CLI: owner/repo] --> TOP[TopOrchestrator]
    TOP -->|parallel| CODE[CodeAnalysisOrchestrator]
    TOP -->|parallel| RISK[RiskOrchestrator]
    CODE -->|parallel| STRUCT[StructureAgent]
    CODE -->|parallel| DEP[DependencyAgent]
    CODE -->|parallel| DOCS[DocsAgent]
    RISK -->|parallel| SEC[SecurityAgent]
    RISK -->|parallel| MAINT[MaintenanceAgent]
    RISK -->|parallel| LIC[LicenseAgent]
    STRUCT & DEP & DOCS & SEC & MAINT & LIC --> GH[Bounded GitHub client]
    CODE -->|CodeReport| TOP
    RISK -->|RiskReport| TOP
    TOP --> REPORT[Deterministic ReportWriter]
```

The optional `--foundry` path uses Microsoft Agent Framework function tools and
`Agent.as_tool()`: a report-review child is exposed as a tool to a Foundry hub agent.
It is also injected into `SecurityAgent` as an optional structured reviewer **after** the
deterministic regex scan. Only sanitized findings (never source text or secret values) cross
that boundary. The reviewer is instructed to treat findings as untrusted data and output the
structured schema. Default reports make no LLM calls and remain deterministic.

## Setup

### Bash

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
cp .env.example .env
```

### PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
Copy-Item .env.example .env
```

`GITHUB_TOKEN` is optional for public repositories. For optional Foundry use, configure
`FOUNDRY_PROJECT_ENDPOINT`, `MODEL_DEPLOYMENT_NAME`, and an Azure identity supported by
`DefaultAzureCredential`.

Tracing can use Application Insights by installing `.[telemetry]` and setting
`APPLICATIONINSIGHTS_CONNECTION_STRING`. With tracing enabled and no connection string,
spans use the console exporter. Azure AI credentials are never required for normal runs.

## CLI

The repository argument is one slug:

```bash
python -m due_diligence analyze octocat/Hello-World
python -m due_diligence analyze octocat/Hello-World --verbose
python -m due_diligence analyze octocat/Hello-World --json
python -m due_diligence analyze octocat/Hello-World -o custom/report.md
```

By default the report is `reports/<owner>-<repo>.md`. `--json` additionally saves the raw,
versioned contracts beside it (it does not replace the Markdown output). `--verbose`
prints a Rich top/suborchestrator/specialist tree with duration and status.

### Generated example

```markdown
# Due diligence: `example/library`

## Executive summary
- **Overall score:** 4/5
- **Recommendation:** adopt
- **Status:** partial
- **Agents executed:** 6
- **Total time:** 1.218s

## Code analysis
### Structure
- **Score:** 5/5
- **Default Branch:** `main`

## Partial results
- **Missing:** security
```

## Proposed file structure

```text
pyproject.toml
.env.example
NOTES.md
src/due_diligence/
  __init__.py  __main__.py  cli.py  config.py  contracts.py
  github_client.py  tracing.py  llm.py  secrets.py
  agents/
    structure.py dependency.py docs.py security.py
    maintenance.py license.py report_writer.py
  orchestrators/
    top.py code_analysis.py risk.py
tests/
```

## GitHub and safety boundaries

The client uses the REST repository, languages, recursive tree, README, contents,
commits, issues, releases, contributors, and license endpoints. It is limited by timeout,
concurrency, total-request budget, and response size. API responses are persisted as
0600 JSON cache files under configurable `GITHUB_CACHE_DIR` (default `.cache/github`).
ETag/304 responses refresh the cache TTL.

At most `GITHUB_MAX_FILE_DOWNLOADS=30` file payloads are downloaded, and each is limited to
`GITHUB_MAX_FILE_BYTES=200000`; the API client enforces both across all specialists.
Agents select only relevant manifests/text candidates. Primary limits use
`X-RateLimit-Reset`; secondary limits use `Retry-After`, reset, or GitHub's one-minute
minimum. Exceptions clearly identify the category and retry delay. Secret-shaped values
are never copied into findings or reports.

## Contracts, status, scoring, and tracing

Every Pydantic contract forbids unknown fields and carries a literal contract version.
`CodeReport` and `RiskReport` each expose `complete|partial`, a `missing` tuple, failures,
and trace records. A failed specialist produces no fabricated area result. Available
reviews remain usable.

Each of Structure, Dependencies, Documentation, Security, Maintenance, and License has a
1-5 score. The report explicitly exposes `overall_score` and `recommendation`. `AgentTrace`
records top, suborchestrator, and specialist duration/status; verbose output renders it.
Every report and CLI run ends with a summary of `3 levels · agents · partial · total`.

Dependency scoring uses a documented local heuristic, not an advisory database:
exact three-part `==`/`===` or npm/go `@` versions are pinned, while ranges/bare versions
are unpinned. Explicit major 0/1 declarations are surfaced as possibly old. This is
deterministic and intentionally conservative.

Documentation scoring considers README presence, at least 500 characters, at least three
sections, `CONTRIBUTING`, and a `docs/` folder. README length and section titles are included
in raw contracts. License concerns remain isolated in `LicenseAgent`.

Trade-offs:

- Strict contract versions and narrow adapters add small mapping overhead, but make
  specialist replacement and semantic migration safe.
- Parallel fan-out lowers latency, while a shared file/request budget can produce a
  deterministic partial report under tight quotas.
- Deterministic scoring is auditable; the optional Foundry review is advisory rather than a
  hidden replacement for evidence.

## Adding LicenseAgent (extension diff)

`LicenseAgent` demonstrates adding a narrow agent:

| File changed | Purpose |
| --- | --- |
| `contracts.py` | Add versioned `LicenseReview` and the `RiskReport.license` field. |
| `agents/license.py` | Implement the GitHub license specialist. |
| `orchestrators/risk.py` | Schedule `LicenseAgent` and map success/failure into the aggregate. |
| `cli.py` | Wire the specialist into the production Risk branch. |
| `agents/report_writer.py` | Render score/findings deterministically. |
| `tests/test_orchestration.py` | Verify concurrent and partial behavior. |

No top-orchestrator knowledge of GitHub, license endpoint details, or an LLM is required.

## Test

```bash
pytest
ruff check .
```

All tests use fakes/mock transports. They make no GitHub, Foundry, or other network calls.
