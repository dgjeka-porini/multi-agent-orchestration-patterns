from due_diligence.contracts import DocumentationReview, Finding, RepositoryRef
from due_diligence.github_client import GitHubClient


class DocumentationAgent:
    name = "documentation"

    def __init__(self, github: GitHubClient) -> None:
        self.github = github

    async def run(self, repository: RepositoryRef) -> DocumentationReview:
        tree = await self.github.tree(repository.owner, repository.name)
        files = tuple(
            sorted(
                item["path"]
                for item in tree.get("tree", ())
                if item.get("type") == "blob"
                and (
                    item.get("path", "").lower().startswith("docs/")
                    or item.get("path", "").lower() in {"readme", "readme.md", "contributing.md"}
                    or item.get("path", "").lower().endswith("/readme.md")
                )
            )
        )
        has_readme = any(item.rsplit("/", 1)[-1].lower().startswith("readme") for item in files)
        findings = ()
        if not has_readme:
            findings = (
                Finding(
                    severity="medium",
                    title="README is missing",
                    detail="No README file was found in the repository tree.",
                ),
            )
        return DocumentationReview(files=files, has_readme=has_readme, findings=findings)
