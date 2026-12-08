"""Stateful maker-checker iteration loop."""

import asyncio
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Protocol

from ..bicep_cli import BicepCLI
from ..models import CheckResult, Decision, IterationRecord, JudgeVerdict, MakerOutput
from .decision import build_feedback, choose_decision
from .gates import gate_passed, judge_passed, run_rule_gate


class Maker(Protocol):
    """Maker dependency accepted by the supervisor."""

    async def generate(
        self, request: str, *, previous_code: str | None = None, feedback: str | None = None
    ) -> MakerOutput: ...


class Judge(Protocol):
    """Judge dependency accepted by the supervisor."""

    async def judge(self, request: str, code: str) -> JudgeVerdict: ...


class EscalationChoice(Protocol):
    """Interactive escalation callback."""

    def __call__(self, code: str, feedback: str) -> tuple[str, str | None]: ...


def create_output_dir(root: Path = Path("output")) -> Path:
    """Create a collision-resistant timestamp-named output directory."""
    from datetime import datetime

    directory = root / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True, exist_ok=False)
    return directory


async def validate_bicep(
    path: Path,
    request: str,
    judge: Judge | None,
    *,
    compiler: BicepCLI | None = None,
    skip_judge: bool = False,
) -> tuple[list[CheckResult], JudgeVerdict | None]:
    """Run deterministic checks first, then the LLM gate only when they pass."""
    results = run_rule_gate(path, compiler)
    verdict: JudgeVerdict | None = None
    if gate_passed(results) and not skip_judge:
        if judge is None:
            raise ValueError("A judge is required unless --skip-judge is used.")
        verdict = await judge.judge(request, path.read_text(encoding="utf-8"))
    return results, verdict


class Supervisor:
    """Coordinate the Maker and both validation gates."""

    def __init__(
        self,
        maker: Maker,
        judge: Judge | None,
        compiler: BicepCLI | None = None,
        escalation: EscalationChoice | None = None,
    ) -> None:
        self.maker = maker
        self.judge = judge
        self.compiler = compiler
        self.escalation = escalation or self._unsupported_escalation

    @staticmethod
    def _unsupported_escalation(code: str, feedback: str) -> tuple[str, str | None]:
        raise RuntimeError("Human escalation was required but no interactive handler was provided.")

    async def generate(
        self,
        request: str,
        *,
        max_attempts: int = 3,
        skip_judge: bool = False,
        output_root: Path = Path("output"),
    ) -> Path:
        """Run bounded automatic retries and at most one interactive retry."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1.")
        output_dir = create_output_dir(output_root)
        iterations: list[IterationRecord] = []
        previous_code: str | None = None
        feedback: str | None = None
        # max_attempts automatic attempts plus one human-requested retry is the hard limit.
        hard_limit = max_attempts + 1
        for attempt in range(1, hard_limit + 1):
            started = perf_counter()
            generated = await self.maker.generate(
                request, previous_code=previous_code, feedback=feedback
            )
            previous_code = generated.bicep
            bicep_path = output_dir / f"attempt_{attempt}.bicep"
            bicep_path.write_text(generated.bicep, encoding="utf-8")
            if generated.parameters:
                (output_dir / f"attempt_{attempt}.bicepparam").write_text(
                    generated.parameters, encoding="utf-8"
                )

            rules, verdict = await validate_bicep(
                bicep_path,
                request,
                self.judge,
                compiler=self.compiler,
                skip_judge=skip_judge,
            )
            rules_ok = gate_passed(rules)
            judge_ok = judge_passed(verdict, skipped=skip_judge)
            automatic_attempt = attempt <= max_attempts
            decision = choose_decision(
                rules_ok,
                judge_ok,
                attempt=attempt if automatic_attempt else max_attempts,
                max_attempts=max_attempts,
            )
            feedback = build_feedback(rules, verdict) if decision != Decision.APPROVE else None
            iterations.append(
                IterationRecord(
                    attempt=attempt,
                    code_hash=sha256(generated.bicep.encode()).hexdigest(),
                    rule_results=rules,
                    judge_verdict=verdict,
                    decision=decision,
                    feedback_sent=feedback,
                    duration_seconds=perf_counter() - started,
                )
            )
            self._write_log(output_dir, iterations)

            if decision == Decision.APPROVE:
                self._write_final(output_dir, generated)
                return output_dir
            if decision == Decision.ESCALATE:
                if attempt >= hard_limit:
                    break
                action, human_feedback = self.escalation(generated.bicep, feedback or "")
                if action == "approve" and attempt >= max_attempts:
                    self._write_final(output_dir, generated)
                    return output_dir
                if action == "retry" and attempt == max_attempts:
                    feedback = human_feedback
                    continue
                break
        raise RuntimeError(f"Generation aborted or hard iteration limit {hard_limit} reached.")

    @staticmethod
    def _write_final(output_dir: Path, generated: MakerOutput) -> None:
        (output_dir / "main.bicep").write_text(generated.bicep, encoding="utf-8")
        if generated.parameters:
            (output_dir / "main.bicepparam").write_text(generated.parameters, encoding="utf-8")

    @staticmethod
    def _write_log(output_dir: Path, iterations: list[IterationRecord]) -> None:
        payload = [item.model_dump(mode="json") for item in iterations]
        (output_dir / "iterations.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )


def run_generate(supervisor: Supervisor, **kwargs: object) -> Path:
    """Synchronous bridge used by Typer."""
    return asyncio.run(supervisor.generate(**kwargs))
