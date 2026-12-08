import base64

from due_diligence.agents.dependency import DependencyAgent
from due_diligence.agents.docs import DocsAgent
from due_diligence.agents.maintenance import MaintenanceAgent
from due_diligence.agents.report_writer import ReportWriter, ReportWriterAgent
from due_diligence.agents.security import SecurityAgent
from due_diligence.contracts import Finding, RepositoryRef

REPOSITORY = RepositoryRef(owner="octo", name="repo")


def encoded(text: str) -> dict:
    return {
        "encoding": "base64",
        "content": base64.b64encode(text.encode()).decode(),
        "size": len(text),
    }


class FakeGitHub:
    max_file_downloads = 30
    max_file_bytes = 200_000

    def __init__(self) -> None:
        self.files = {
            "requirements.txt": encoded("pinned==2.3.4\nrange>=1.2\nbare\n"),
            "README.md": encoded(
                "# Title\n\n" + ("text " * 120) + "\n## Install\nx\n## Usage\ny\n"
            ),
        }

    async def tree(self, *_args):
        return {
            "tree": [
                {"type": "blob", "path": "requirements.txt", "size": 100},
                {"type": "blob", "path": "README.md", "size": 1000},
                {"type": "blob", "path": "CONTRIBUTING.md", "size": 100},
                {"type": "blob", "path": "docs/guide.md", "size": 100},
            ]
        }

    async def contents(self, _owner, _repo, path):
        return self.files[path]

    async def readme(self, *_args):
        return self.files["README.md"]

    async def list_json(self, _owner, _repo, resource, *, per_page, params=None):
        del per_page
        if resource == "issues":
            assert params == {"state": "all"}
        if resource == "issues":
            return [
                {"state": "open"},
                {"state": "closed"},
                {"state": "closed", "pull_request": {}},
            ]
        if resource == "releases":
            return [{"id": 1}]
        if resource == "contributors":
            return [{"id": 1}, {"id": 2}]
        return [{"sha": "a"}]


async def test_dependency_agent_reports_pinned_unpinned_and_old_major() -> None:
    review = await DependencyAgent(FakeGitHub()).run(REPOSITORY)
    assert review.pinned_count == 1
    assert review.unpinned_count == 2
    assert any("old major" in item.title.lower() for item in review.findings)
    assert any("unpinned" in item.title.lower() for item in review.findings)


async def test_docs_agent_scores_quality_and_tracks_docs() -> None:
    review = await DocsAgent(FakeGitHub()).run(REPOSITORY)
    assert review.score == 5
    assert review.has_readme
    assert review.has_contributing
    assert review.docs_file_count == 1
    assert review.readme_length >= 500
    assert len(review.readme_sections) >= 3


async def test_maintenance_counts_open_and_closed_issues() -> None:
    review = await MaintenanceAgent(FakeGitHub()).run(REPOSITORY)
    assert review.open_issues == 1
    assert review.closed_issues == 2


async def test_security_reviewer_only_receives_sanitized_findings() -> None:
    class Reviewer:
        def __init__(self) -> None:
            self.received: tuple[Finding, ...] = ()

        async def review_security(self, findings, repository):
            self.received = findings
            assert repository == REPOSITORY
            return findings

    reviewer = Reviewer()
    github = FakeGitHub()
    github.files["secret.py"] = encoded("token=ghp_" + "a" * 36)

    async def tree(*_args):
        return {
            "tree": [{"type": "blob", "path": "secret.py", "size": 50}]
        }

    github.tree = tree
    review = await SecurityAgent(github, reviewer=reviewer).run(REPOSITORY)
    assert review.possible_secrets == ("secret.py",)
    assert reviewer.received
    assert "ghp_" not in reviewer.received[0].model_dump_json()


def test_report_writer_exact_class_name() -> None:
    assert ReportWriter is ReportWriterAgent


def test_telemetry_config_imports_optional_exporter_lazily(monkeypatch) -> None:
    import sys

    from due_diligence import tracing

    class Exporter:
        def __init__(self, connection_string):
            self.connection_string = connection_string

    class Provider:
        def __init__(self) -> None:
            self.processors = []

        def add_span_processor(self, processor):
            self.processors.append(processor)

    module = type(sys)("azure.monitor.opentelemetry.exporter")
    module.AzureMonitorTraceExporter = Exporter
    monkeypatch.setitem(sys.modules, "azure.monitor.opentelemetry.exporter", module)
    monkeypatch.setattr(tracing.trace, "get_tracer_provider", lambda: object())
    monkeypatch.setattr(tracing, "TracerProvider", Provider)
    monkeypatch.setattr(tracing.trace, "set_tracer_provider", lambda provider: None)
    monkeypatch.setattr(tracing, "SimpleSpanProcessor", lambda exporter: exporter)

    tracing.configure_tracing(True, "InstrumentationKey=test")


def test_telemetry_dependency_is_optional_and_settings_accept_string() -> None:
    from due_diligence.config import Settings

    settings = Settings(applicationinsights_connection_string="InstrumentationKey=test")
    assert settings.applicationinsights_connection_string
