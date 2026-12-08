# Azure Bicep Supervisor (maker-checker)

A Python 3.11+ CLI demo of the supervisor pattern using Microsoft Agent
Framework and models hosted in Microsoft Foundry. A Maker agent creates Bicep,
while deterministic Python orchestration runs a rule gate and then an LLM judge.
The supervisor approves, retries with structured feedback, or escalates.

> This project only generates and validates Bicep. It never deploys resources
> to Azure.

## Architecture

The supervisor is Python orchestration, not a free-form agent: its policy is
testable and bounded. The maker and judge are LLM agents. Deterministic checks
run first, saving judge tokens whenever compilation or a safety rule fails.

```mermaid
flowchart TD
    A[User request] --> B[MakerAgent: generate Bicep]
    B --> C[Rule gate: compile + regex checks]
    C -->|fail| D{Attempts left?}
    C -->|pass| E[JudgeAgent + Microsoft Learn MCP]
    E -->|pass| F[Approve and save output]
    E -->|fail| D
    D -->|yes| G[Structured feedback: fix only these issues]
    G --> B
    D -->|no| H[Human: approve / retry once / abort]
    H -->|retry once| B
    H -->|approve| F
```

## Setup

Prerequisites: Python 3.11+, Azure CLI with Bicep (or standalone `bicep`), and
Azure access to a Foundry project. Authenticate with a method supported by
`DefaultAzureCredential`, for example `az login`.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
cp .env.example .env
az bicep install
```

PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
az bicep install
```

Set `FOUNDRY_PROJECT_ENDPOINT` and `MODEL_DEPLOYMENT_NAME` in `.env`. Optionally
set `JUDGE_MODEL_DEPLOYMENT_NAME` and `MAX_ATTEMPTS`.

## Run

```bash
python -m bicep_supervisor generate \
  "App Service with Key Vault and system-assigned managed identity, Sweden Central"
python -m bicep_supervisor generate "Private storage account" --max-attempts 2 -v
python -m bicep_supervisor validate samples/hardcoded-secret.bicep --skip-judge
python -m bicep_supervisor show-log output/<timestamp>
```

`--skip-judge` intentionally runs only deterministic gates and is useful for
offline development. `validate` also exits non-zero if a gate fails. Every
generated run saves `attempt_N.bicep`, `iterations.json`, and approved
`main.bicep` under `output/<timestamp>/`. Logs include hashes, checks, decisions,
feedback, timing, and token data when supplied by a client.

## Example iteration history

An illustrative run (not generated during setup or tests):

```json
[
  {
    "attempt": 1,
    "decision": "retry",
    "rule_results": [
      {"name": "bicep-build", "passed": true},
      {"name": "no-hardcoded-secrets", "passed": false,
       "message": "Hardcoded secret-like value found near 'adminPassword'."}
    ],
    "judge_verdict": null,
    "feedback_sent": "- [no-hardcoded-secrets] Use an @secure() parameter or Key Vault."
  },
  {
    "attempt": 2,
    "decision": "approve",
    "judge_verdict": {
      "score": 9,
      "passed": true,
      "issues": [],
      "references": ["https://learn.microsoft.com/azure/key-vault/general/rbac-guide"]
    },
    "feedback_sent": null
  }
]
```

## Trade-offs

- A Foundry judge can provide current, Learn-grounded best-practice guidance,
  but costs tokens and adds latency. Rule failures therefore skip it.
- Retries can oscillate or undo unrelated code. Feedback tells the Maker to fix
  only listed problems, and the supervisor enforces a hard iteration limit.
- Regex checks are fast and explainable but cannot understand full Bicep
  semantics; the compiler and judge complement them.

## Development

```bash
pytest
ruff check .
```

Tests use fakes and mocked subprocesses, so they do not call Foundry or require
Bicep. See `NOTES.md` for API verification notes.
