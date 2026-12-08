import asyncio

from due_diligence.contracts import Finding, MaintenanceReview, RepositoryRef
from due_diligence.github_client import GitHubClient


class MaintenanceAgent:
    name = "maintenance"

    def __init__(self, github: GitHubClient) -> None:
        self.github = github

    async def run(self, repository: RepositoryRef) -> MaintenanceReview:
        metadata, commits, issues, releases = await asyncio.gather(
            self.github.repository(repository.owner, repository.name),
            self.github.list_json(repository.owner, repository.name, "commits", per_page=100),
            self.github.list_json(repository.owner, repository.name, "issues", per_page=100),
            self.github.list_json(repository.owner, repository.name, "releases", per_page=100),
        )
        open_issues = sum(
            not issue.get("pull_request") and issue.get("state") == "open" for issue in issues
        )
        findings: list[Finding] = []
        if metadata.get("archived"):
            findings.append(
                Finding(
                    severity="high",
                    title="Repository is archived",
                    detail="GitHub marks this repository as archived.",
                )
            )
        if not releases:
            findings.append(
                Finding(
                    severity="low",
                    title="No published releases",
                    detail="The GitHub releases endpoint returned no releases.",
                )
            )
        return MaintenanceReview(
            default_branch=metadata.get("default_branch"),
            recent_commits=len(commits),
            open_issues=open_issues,
            release_count=len(releases),
            findings=tuple(findings),
        )
