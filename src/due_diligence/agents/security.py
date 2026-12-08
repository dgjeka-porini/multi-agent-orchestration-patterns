import asyncio
import base64
from typing import Any

from due_diligence.contracts import Finding, RepositoryRef, SecurityReview
from due_diligence.github_client import GitHubClient
from due_diligence.secrets import SecretsScanner

SCANNABLE_SUFFIXES = (
    ".env.example",
    ".py",
    ".js",
    ".ts",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".properties",
    ".sh",
)


class SecurityAgent:
    name = "security"

    def __init__(self, github: GitHubClient) -> None:
        self.github = github

    async def run(self, repository: RepositoryRef) -> SecurityReview:
        tree = await self.github.tree(repository.owner, repository.name)
        items = tree.get("tree", ())
        policy = any(
            item.get("path", "").lower() in {
                "security.md",
                ".github/security.md",
                "docs/security.md",
            }
            for item in items
        )
        candidates = tuple(
            sorted(
                item["path"]
                for item in items
                if item.get("type") == "blob"
                and int(item.get("size") or 0) <= 200_000
                and item.get("path", "").endswith(SCANNABLE_SUFFIXES)
            )
        )[:30]
        payloads = await asyncio.gather(
            *(self.github.contents(repository.owner, repository.name, path) for path in candidates),
            return_exceptions=True,
        )
        leaked_paths: list[str] = []
        for path, payload in zip(candidates, payloads, strict=True):
            if isinstance(payload, BaseException):
                if isinstance(payload, asyncio.CancelledError):
                    raise payload
                continue
            text = self._decode_content(payload)
            if SecretsScanner.scan(text):
                leaked_paths.append(path)
        findings: list[Finding] = []
        if not policy:
            findings.append(
                Finding(
                    severity="medium",
                    title="No security policy",
                    detail="No SECURITY.md file was found.",
                )
            )
        if leaked_paths:
            findings.append(
                Finding(
                    severity="critical",
                    title="Potential committed secrets",
                    detail=(
                        "Credential-like values were found; paths are listed without secret values."
                    ),
                    evidence=", ".join(leaked_paths),
                )
            )
        return SecurityReview(
            has_security_policy=policy,
            possible_secrets=tuple(leaked_paths),
            findings=tuple(findings),
        )

    @staticmethod
    def _decode_content(payload: dict[str, Any]) -> str:
        value = payload.get("content")
        if payload.get("encoding") != "base64" or not isinstance(value, str):
            return ""
        try:
            return base64.b64decode(value).decode("utf-8", errors="replace")
        except ValueError:
            return ""
