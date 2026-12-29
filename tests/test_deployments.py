import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tools import deployments
from tools.deployments import changed, main, new_commit

OLD = "main-20261229100000-aaaaaaa"
NEW = "main-20261229110000-bbbbbbb"


def test_a_newer_commit_is_a_new_version() -> None:
    assert new_commit(OLD, NEW) == "bbbbbbb"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (NEW, NEW),  # nothing changed
        (NEW, OLD),  # reverted
        (OLD, "main-20261229120000-aaaaaaa"),  # same commit built again
        (OLD, "latest"),
    ],
)
def test_no_new_version(before: str, after: str) -> None:
    assert new_commit(before, after) is None


def test_changed_lists_only_the_application_with_a_new_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def show(spec: str) -> str:
        tag = NEW if spec.startswith("HEAD:apps/sites/") else OLD
        return f"images:\n  - name: x\n    newTag: {tag}\n"

    assert changed(show) == [{"app": "sites", "commit": "bbbbbbb"}]
    monkeypatch.setattr(deployments, "git_show", show)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    assert main(["changed"]) == 0
    text = (tmp_path / "out").read_text(encoding="utf-8")
    assert json.loads(text.removeprefix("apps=")) == [{"app": "sites", "commit": "bbbbbbb"}]


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    seen: list[tuple[str, Any]] = []

    def api(path: str, body: Any = None) -> Any:
        seen.append((path, body))
        if "/commits/" in path:
            return {"sha": "b" * 40, "commit": {"committer": {"date": "2026-12-29T11:00:00Z"}}}
        return {"id": 7}

    monkeypatch.setattr(deployments, "api", api)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    return seen


def test_record_writes_the_seconds_since_the_merge(
    monkeypatch: pytest.MonkeyPatch, calls: list[tuple[str, Any]]
) -> None:
    live = datetime(2026, 12, 29, 11, 5, tzinfo=UTC)
    monkeypatch.setattr(deployments, "wait_for", lambda address, commit: live)
    assert main(["record", "sites", "bbbbbbb"]) == 0
    assert calls[1][0] == "/repos/o/r/deployments"
    assert calls[1][1]["environment"] == "sites"
    assert calls[1][1]["payload"] == {"commit": "b" * 40, "seconds": 300}
    assert calls[2][0] == "/repos/o/r/deployments/7/statuses"
    assert calls[2][1]["state"] == "success"


def test_a_version_that_does_not_appear_is_a_failure(
    monkeypatch: pytest.MonkeyPatch, calls: list[tuple[str, Any]]
) -> None:
    monkeypatch.setattr(deployments, "wait_for", lambda address, commit: None)
    assert main(["record", "dogbot", "bbbbbbb"]) == 1
    assert "seconds" not in calls[1][1]["payload"]
    assert calls[2][1]["state"] == "failure"


def test_wait_until_the_address_answers_with_the_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = iter(["", "a" * 40, "b" * 40])
    monkeypatch.setattr(deployments, "answer", lambda address: next(answers))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    assert deployments.wait_for("https://x.example/version", "bbbbbbb") is not None


def test_wait_gives_up(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([0.0, 1.0, 901.0])
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    monkeypatch.setattr(deployments, "answer", lambda address: "")
    assert deployments.wait_for("https://x.example/version", "bbbbbbb") is None


def test_wrong_arguments_show_the_usage() -> None:
    assert main(["record", "unknown", "bbbbbbb"]) == 2
