import base64
import re

from due_diligence.contracts import DocumentationReview, Finding, RepositoryRef
from due_diligence.github_client import GitHubClient
from due_diligence.secrets import SecretsScanner


class DocsAgent:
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
        has_contributing = any(
            item.rsplit("/", 1)[-1].lower() == "contributing.md" for item in files
        )
        docs_file_count = sum(item.lower().startswith("docs/") for item in files)
        readme = None
        readme_length = 0
        readme_sections: tuple[str, ...] = ()
        if has_readme:
            payload = await self.github.readme(repository.owner, repository.name)
            encoded = payload.get("content")
            if payload.get("encoding") == "base64" and isinstance(encoded, str):
                readme = SecretsScanner.redact(
                    base64.b64decode(encoded).decode("utf-8", errors="replace")[:10000]
                )
                readme_length = len(readme)
                readme_sections = tuple(
                    match.strip()
                    for match in re.findall(r"(?m)^#{1,3}\s+(.+)$", readme)
                )
        findings = ()
        if not has_readme:
            findings = (
                Finding(
                    severity="medium",
                    title="README is missing",
                    detail="No README file was found in the repository tree.",
                ),
            )
        score = 5 if has_readme else 2
        if has_readme:
            score = 1
            score += readme_length >= 500
            score += len(readme_sections) >= 3
            score += has_contributing
            score += docs_file_count > 0
        return DocumentationReview(
            files=files,
            readme=readme,
            has_readme=has_readme,
            readme_length=readme_length,
            readme_sections=readme_sections,
            has_contributing=has_contributing,
            docs_file_count=docs_file_count,
            findings=findings,
            score=score,
        )


DocumentationAgent = DocsAgent
