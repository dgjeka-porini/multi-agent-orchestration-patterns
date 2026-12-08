"""Tests for compiler invocation and output capture."""

import subprocess
from pathlib import Path
from unittest.mock import patch

from bicep_supervisor.bicep_cli import BicepCLI


def test_build_invokes_configured_compiler(tmp_path: Path) -> None:
    target = tmp_path / "main.bicep"
    target.write_text("param location string", encoding="utf-8")
    completed = subprocess.CompletedProcess([], 2, "stdout", "compiler error")
    with patch("bicep_supervisor.bicep_cli.subprocess.run", return_value=completed) as run:
        output = BicepCLI(["az", "bicep"]).build(target)
    run.assert_called_once_with(
        ["az", "bicep", "build", "--file", str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert not output.passed
    assert output.stderr == "compiler error"


def test_discovery_falls_back_to_standalone_bicep() -> None:
    with (
        patch("bicep_supervisor.bicep_cli.shutil.which", side_effect=[None, "/bin/bicep"]),
    ):
        assert BicepCLI._discover() == ["bicep"]

