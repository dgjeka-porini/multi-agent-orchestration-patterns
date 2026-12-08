"""Wrapper around the Azure/Bicep command-line compiler."""

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess


@dataclass(frozen=True)
class BuildOutput:
    """Captured result from compiling a Bicep file."""

    returncode: int
    stdout: str
    stderr: str

    @property
    def passed(self) -> bool:
        """Return whether compilation succeeded."""
        return self.returncode == 0

    @property
    def message(self) -> str:
        """Combine compiler output for display."""
        return (self.stderr or self.stdout).strip()


class BicepNotFoundError(RuntimeError):
    """Raised when neither the Azure CLI nor standalone Bicep is installed."""


class BicepCLI:
    """Discover and invoke a supported Bicep compiler."""

    def __init__(self, command: list[str] | None = None) -> None:
        self.command = command or self._discover()

    @staticmethod
    def _discover() -> list[str]:
        if shutil.which("az"):
            probe = subprocess.run(
                ["az", "bicep", "version"],
                capture_output=True,
                text=True,
                check=False,
            )
            if probe.returncode == 0:
                return ["az", "bicep"]
        if shutil.which("bicep"):
            return ["bicep"]
        raise BicepNotFoundError(
            "Bicep is required. Install the Azure CLI and run 'az bicep install', "
            "or install the standalone 'bicep' executable."
        )

    def build(self, path: Path) -> BuildOutput:
        """Compile `path` and capture all output without raising."""
        completed = subprocess.run(
            [*self.command, "build", "--file", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        return BuildOutput(completed.returncode, completed.stdout, completed.stderr)

