# Multi-agent orchestration patterns

Tre esempi Python 3.11+ che mostrano come coordinare agenti specializzati con
[Microsoft Agent Framework](https://github.com/microsoft/agent-framework) e
modelli ospitati in Microsoft Foundry:

| Esempio | Pattern | Caso d'uso |
| --- | --- | --- |
| [`hub-and-spoke/`](hub-and-spoke) | Hub-and-spoke | Pianificazione di un viaggio tramite agenti meteo, attività e budget |
| [`hierarchical/`](hierarchical) | Orchestrazione gerarchica | Due diligence di un repository GitHub con specialisti isolati |
| [`supervisor/`](supervisor) | Maker-checker supervisionato | Generazione e validazione iterativa di Bicep |

Gli esempi hanno obiettivi diversi ma condividono contratti tipizzati, strumenti
delimitati, timeout o limiti di esecuzione, risultati parziali gestiti in modo
esplicito e test senza chiamate di rete reali.

## Quale pattern scegliere?

### Hub-and-spoke

Un coordinatore centrale invia il lavoro a più agenti specializzati e sintetizza
i risultati. È adatto quando gli specialisti sono indipendenti e il coordinatore
deve conservare il controllo dell'intero flusso.

```mermaid
flowchart LR
    HUB[TripOrchestrator] --> W[WeatherAgent]
    HUB --> A[ActivitiesAgent]
    HUB --> B[BudgetAgent]
    W & A & B --> HUB
    HUB --> PLAN[Itinerario finale]
```

Il travel planner usa:

- Open-Meteo per previsioni o stime climatiche senza API key;
- profili di costo locali e verificabili per il budget;
- esecuzione parallela con timeout;
- massimo due tentativi automatici per rientrare nel budget;
- tracing di chiamate, gruppi paralleli, fallback e token.

### Gerarchico

Una coordinazione a più livelli nasconde i dettagli degli specialisti al livello
superiore. Ogni sotto-orchestratore restituisce un contratto aggregato, rendendo
chiari i confini tra i rami e limitando l'impatto degli errori.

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

La due diligence usa contratti Pydantic versionati, un client GitHub con cache e
budget di richieste, risultati `complete` o `partial` e scoring deterministico.
L'integrazione Foundry è opzionale; il percorso standard non richiede chiamate
LLM.

### Maker-checker supervisionato

Un maker produce l'artefatto, un supervisore deterministico applica i controlli e
un checker LLM valuta la soluzione. Il supervisore gestisce retry limitati,
feedback strutturato ed escalation a una persona.

```mermaid
flowchart LR
    M[Maker] --> G[Rule gate]
    G -->|fallisce| R{Tentativi rimasti?}
    G -->|passa| J[Judge]
    J -->|passa| O[Output approvato]
    J -->|fallisce| R
    R -->|sì| F[Feedback mirato]
    F --> M
    R -->|no| H[Escalation umana]
```

Il maker-checker genera Bicep e non distribuisce mai risorse Azure. I controlli
deterministici vengono eseguiti prima del judge per ridurre costo e latenza.

## Requisiti

- Python 3.11 o successivo;
- accesso a un progetto Microsoft Foundry e a un model deployment per gli
  esempi hub-and-spoke e maker-checker; nella due diligence Foundry è opzionale;
- `DefaultAzureCredential` configurata, ad esempio tramite `az login`;
- Azure CLI con Bicep solo per l'esempio `supervisor`;
- un `GITHUB_TOKEN` opzionale per la due diligence di repository pubblici.

Le dipendenze dei tre esempi sono installate separatamente. Ogni progetto usa
un ambiente virtuale proprio.

## Avvio rapido

Esegui ciascun blocco a partire dalla radice del repository.

### 1. Hub-and-spoke

Il progetto root configura il travel planner contenuto in `hub-and-spoke/`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Imposta `FOUNDRY_PROJECT_ENDPOINT` e `MODEL_DEPLOYMENT_NAME` nel file `.env`,
autenticati con `az login`, quindi esegui:

```powershell
travel-planner plan "Viaggio a Madrid dal 18 al 21 settembre, partenza da Milano, budget 700 euro" -v
```

Il risultato viene stampato come Markdown. Usa `--output percorso/file.md` per
salvarlo.

### 2. Gerarchico

```powershell
Set-Location hierarchical
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m due_diligence analyze octocat/Hello-World -v --json
```

Il report Markdown viene scritto in `reports/`; `--json` salva anche i contratti
versionati. `GITHUB_TOKEN` è opzionale per repository pubblici. Aggiungi
`--foundry` solo se vuoi abilitare la review LLM.

### 3. Maker-checker supervisionato

```powershell
Set-Location supervisor
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
az bicep install
python -m bicep_supervisor generate "Private storage account"
```

Per sviluppare offline senza il judge:

```powershell
python -m bicep_supervisor validate samples/hardcoded-secret.bicep --skip-judge
```

## Struttura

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

Il [`README del pattern gerarchico`](hierarchical/README.md) descrive contratti,
score, limiti e cache. Il
[`README del maker-checker`](supervisor/README.md) documenta
decisioni, retry, log e gate Bicep.

## Test e lint

Esegui i comandi nella directory del progetto interessato:

```powershell
pytest
ruff check .
```

I test usano fake, mock o dati locali: non inviano richieste a Foundry, GitHub o
Open-Meteo. Il percorso di test del supervisor non richiede il compilatore Bicep.
