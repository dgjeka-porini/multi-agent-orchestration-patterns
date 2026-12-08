import asyncio

from due_diligence.contracts import Finding, MaintenanceReview, RepositoryRef
from due_diligence.github_client import GitHubClient


class MaintenanceAgent:
    name = "maintenance"

    def __init__(self, github: GitHubClient) -> None:
        self.github = github

    async def run(self, repository: RepositoryRef) -> MaintenanceReview:
        commits, issues, releases, contributors = await asyncio.gather(
            self.github.list_json(repository.owner, repository.name, "commits", per_page=100),
            self.github.list_json(
                repository.owner,
                repository.name,
                "issues",
                per_page=100,
                params={"state": "all"},
            ),
            self.github.list_json(repository.owner, repository.name, "releases", per_page=100),
            self.github.list_json(
                repository.owner, repository.name, "contributors", per_page=100
            ),
        )
        open_issues = sum(
            not issue.get("pull_request") and issue.get("state") == "open" for issue in issues
        )
        closed_issues = sum(
            not issue.get("pull_request") and issue.get("state") == "closed" for issue in issues
        )
        findings: list[Finding] = []
        if not releases:
            findings.append(
                Finding(
                    severity="low",
                    title="No published releases",
                    detail="The GitHub releases endpoint returned no releases.",
                )
            )
        score = min(5, 1 + (len(commits) > 0) + (len(releases) > 0) + (len(contributors) > 1))
        return MaintenanceReview(
            recent_commits=len(commits),
            open_issues=open_issues,
            closed_issues=closed_issues,
            release_count=len(releases),
            contributor_count=len(contributors),
            findings=tuple(findings),
            score=score,
        )
