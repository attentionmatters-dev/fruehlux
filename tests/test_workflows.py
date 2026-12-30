"""Checks for workflow steps whose order or shell keeps a failure from going unnoticed."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def steps(name: str, job: str) -> list[dict[str, Any]]:
    workflow = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    found: list[dict[str, Any]] = workflow["jobs"][job]["steps"]
    return found


def test_a_failed_computation_of_the_figures_fails_the_step() -> None:
    step = next(s for s in steps("outcome.yml", "push") if "| tee" in s.get("run", ""))
    # Only the explicit shell sets pipefail; without it the step has the result of tee.
    assert step["shell"] == "bash"


def test_a_finding_opens_an_issue_even_if_the_figures_cannot_be_sent() -> None:
    names = [s.get("name") or s.get("uses", "") for s in steps("scan-images.yml", "scan")]
    assert names.index("Open an issue") < names.index("./.github/actions/push-figures")
