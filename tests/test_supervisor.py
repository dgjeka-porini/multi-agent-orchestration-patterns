"""Tests for supervisor policy using in-memory fakes."""

import asyncio
from pathlib import Path

import pytest

from bicep_supervisor.bicep_cli import BuildOutput
from bicep_supervisor.models import (
    Decision,
    JudgeVerdict,
    MakerOutput,
)
from bicep_supervisor.supervisor.decision import choose_decision
from bicep_supervisor.supervisor.runner import Supervisor


class FakeCompiler:
    def build(self, path: Path) -> BuildOutput:
        return BuildOutput(0, "", "")


class FakeMaker:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = outputs
        self.feedback: list[str | None] = []

    async def generate(
        self, request: str, *, previous_code: str | None = None, feedback: str | None = None
    ) -> MakerOutput:
        self.feedback.append(feedback)
        return MakerOutput(bicep=self.outputs.pop(0))


class FakeJudge:
    def __init__(self, verdicts: list[JudgeVerdict]) -> None:
        self.verdicts = verdicts

    async def judge(self, request: str, code: str) -> JudgeVerdict:
        return self.verdicts.pop(0)


@pytest.mark.parametrize(
    ("rules", "judge", "attempt", "expected"),
    [
        (True, True, 1, Decision.APPROVE),
        (False, False, 1, Decision.RETRY),
        (True, False, 3, Decision.ESCALATE),
    ],
)
def test_decision_policy(
    rules: bool, judge: bool, attempt: int, expected: Decision
) -> None:
    assert choose_decision(rules, judge, attempt=attempt, max_attempts=3) is expected


def test_rule_failure_retries_without_calling_judge(tmp_path: Path) -> None:
    bad = (
        "param location string = resourceGroup().location\n"
        "param adminPassword string = 'hardcoded'\n"
    )
    good = (
        "param location string = resourceGroup().location\n"
        "resource account 'Microsoft.Storage/storageAccounts@2023-05-01' = {\n"
        "  name: 'safeaccount'\n location: location\n"
        "}\n"
    )
    maker = FakeMaker([bad, good])
    judge = FakeJudge([JudgeVerdict(score=9, passed=True)])
    supervisor = Supervisor(maker, judge, compiler=FakeCompiler())
    output = asyncio.run(
        supervisor.generate(
            "storage account", max_attempts=3, skip_judge=False, output_root=tmp_path
        )
    )
    assert (output / "main.bicep").read_text(encoding="utf-8") == good
    assert len(maker.feedback) == 2
    assert maker.feedback[1] and "hardcoded-secrets" in maker.feedback[1]


def test_hard_limit_allows_only_one_human_retry(tmp_path: Path) -> None:
    code = "resource x 'Microsoft.Web/sites@2023-12-01' = {\nname: 'x'\nlocation: 'westus'\n}\n"
    maker = FakeMaker([code, code])
    choices = [("retry", "use a location parameter")]
    supervisor = Supervisor(
        maker,
        None,
        compiler=FakeCompiler(),
        escalation=lambda _code, _feedback: choices.pop(0),
    )
    with pytest.raises(RuntimeError, match="hard iteration limit"):
        asyncio.run(
            supervisor.generate(
                "web app", max_attempts=1, skip_judge=True, output_root=tmp_path
            )
        )
    assert len(maker.feedback) == 2
