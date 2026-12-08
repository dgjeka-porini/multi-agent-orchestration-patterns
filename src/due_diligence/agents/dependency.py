import asyncio
import base64
import json
import re
import tomllib
from typing import Any

from due_diligence.contracts import DependencyReview, Finding, RepositoryRef
from due_diligence.github_client import GitHubClient

MANIFEST_NAMES = {
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "Gemfile",
    "pom.xml",
}


class DependencyAgent:
    name = "dependency"

    def __init__(self, github: GitHubClient) -> None:
        self.github = github

    async def run(self, repository: RepositoryRef) -> DependencyReview:
        tree = await self.github.tree(repository.owner, repository.name)
        paths = tuple(
            sorted(
                item["path"]
                for item in tree.get("tree", ())
                if item.get("type") == "blob"
                and item.get("path", "").rsplit("/", 1)[-1] in MANIFEST_NAMES
            )
        )[:30]
        payloads = await asyncio.gather(
            *(self.github.contents(repository.owner, repository.name, path) for path in paths)
        )
        dependencies: set[str] = set()
        for path, payload in zip(paths, payloads, strict=True):
            text = self._decode_content(payload)
            if not text:
                continue
            dependencies.update(self._extract(path, text))
        findings: list[Finding] = []
        if not paths:
            findings.append(
                Finding(
                    severity="medium",
                    title="No recognized dependency manifest",
                    detail="The repository did not contain a supported dependency manifest.",
                )
            )
        return DependencyReview(
            manifests=paths,
            dependencies=tuple(sorted(dependencies)),
            findings=tuple(findings),
        )

    @staticmethod
    def _decode_content(payload: dict[str, Any]) -> str:
        content = payload.get("content")
        if payload.get("encoding") != "base64" or not isinstance(content, str):
            return ""
        try:
            return base64.b64decode(content).decode("utf-8", errors="replace")
        except (ValueError, UnicodeError):
            return ""

    @staticmethod
    def _extract(path: str, text: str) -> set[str]:
        basename = path.rsplit("/", 1)[-1]
        try:
            if basename == "pyproject.toml":
                data = tomllib.loads(text)
                return {
                    str(name).split("[", 1)[0].split(";", 1)[0].strip()
                    for name in data.get("project", {}).get("dependencies", ())
                } | {
                    str(name)
                    for values in data.get("project", {}).get("optional-dependencies", {}).values()
                    for name in values
                }
            if basename == "package.json":
                data = json.loads(text)
                return set(data.get("dependencies", ())) | set(data.get("devDependencies", ()))
        except (tomllib.TOMLDecodeError, json.JSONDecodeError, TypeError):
            return set()
        if basename.startswith("requirements"):
            return {
                line.split(";", 1)[0].strip()
                for line in text.splitlines()
                if line.strip() and not line.lstrip().startswith(("#", "-"))
            }
        if basename == "go.mod":
            return set(re.findall(r"(?m)^\s*([^\s]+)\s+v[0-9]", text))
        return set()
