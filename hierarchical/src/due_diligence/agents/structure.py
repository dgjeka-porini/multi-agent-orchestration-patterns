import asyncio

from due_diligence.contracts import Finding, RepositoryRef, StructureReview
from due_diligence.github_client import GitHubClient


class StructureAgent:
    name = "structure"

    def __init__(self, github: GitHubClient) -> None:
        self.github = github

    async def run(self, repository: RepositoryRef) -> StructureReview:
        metadata, tree, languages = await asyncio.gather(
            self.github.repository(repository.owner, repository.name),
            self.github.tree(repository.owner, repository.name),
            self.github.languages(repository.owner, repository.name),
        )
        items = tree.get("tree", ())
        blobs = [item for item in items if item.get("type") == "blob"]
        top_level = tuple(sorted({item.get("path", "").split("/", 1)[0] for item in items}))
        findings: list[Finding] = []
        score = 5
        if tree.get("truncated"):
            findings.append(
                Finding(
                    severity="medium",
                    title="Repository tree was truncated",
                    detail="GitHub truncated the recursive tree response; structure is incomplete.",
                )
            )
            score = 3
        return StructureReview(
            languages=tuple(sorted(languages.items())),
            default_branch=metadata.get("default_branch"),
            top_level=top_level,
            file_count=len(blobs),
            score=score,
            findings=tuple(findings),
        )
