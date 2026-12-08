import re


class SecretsScanner:
    patterns = (
        re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,255}\b"),
        re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,255}\b"),
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"\b(?:sk|pk)_live_[A-Za-z0-9]{16,}\b"),
        re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    )

    @classmethod
    def scan(cls, text: str) -> tuple[str, ...]:
        return tuple(match.group(0) for pattern in cls.patterns for match in pattern.finditer(text))

    @classmethod
    def redact(cls, text: str) -> str:
        for pattern in cls.patterns:
            text = pattern.sub("[REDACTED SECRET]", text)
        return text
