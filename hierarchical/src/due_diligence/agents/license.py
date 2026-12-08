from due_diligence.contracts import Finding, LicenseReview, RepositoryRef
from due_diligence.github_client import GitHubClient, GitHubError


class LicenseAgent:
    """Independent extension specialist; add another agent without changing the top layer."""

    name = "license"

    def __init__(self, github: GitHubClient) -> None:
        self.github = github

    async def run(self, repository: RepositoryRef) -> LicenseReview:
        try:
            data = await self.github.get_json(f"repos/{repository.owner}/{repository.name}/license")
        except GitHubError as exc:
            if exc.status_code != 404:
                raise
            return LicenseReview(
                score=1,
                findings=(
                    Finding(
                        severity="high",
                        title="License is missing",
                        detail="GitHub has no detected license for this repository.",
                    ),
                )
            )
        license_data = data.get("license") or {}
        spdx_id = license_data.get("spdx_id")
        path = data.get("path")
        findings: tuple[Finding, ...] = ()
        if not spdx_id or spdx_id == "NOASSERTION":
            findings = (
                Finding(
                    severity="high",
                    title="License is missing or indeterminate",
                    detail="GitHub could not identify an SPDX license for the repository.",
                ),
            )
        valid_license = bool(spdx_id and spdx_id != "NOASSERTION")
        return LicenseReview(
            spdx_id=spdx_id,
            path=path,
            findings=findings,
            score=5 if valid_license else 1,
        )
