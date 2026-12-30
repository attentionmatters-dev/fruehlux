from datetime import UTC, datetime
from typing import Any

import pytest

from tools import outcome_figures
from tools.outcome_figures import (
    REBUILDS,
    deployment_figures,
    deployment_seconds,
    figures,
    main,
    rebuilds,
)

TWO = """
[[rebuild]]
start = 2026-12-11T10:00:00Z
end = 2026-12-11T11:00:00Z
[[rebuild]]
start = 2027-01-02T10:00:00Z
end = 2027-01-02T10:20:00Z
"""


def test_duration_and_day_of_the_last_rebuild() -> None:
    text = figures(rebuilds(TWO))
    assert "outcome_fruehlux_rebuild_last_seconds 1200\n" in text
    assert "outcome_fruehlux_rebuild_last_timestamp_seconds 1798885200\n" in text


def test_no_rebuild_gives_no_series() -> None:
    assert figures(rebuilds("")) == ""


def test_an_end_before_the_start_is_an_error() -> None:
    with pytest.raises(ValueError, match="end is not after start"):
        rebuilds("[[rebuild]]\nstart = 2026-12-11T10:00:00Z\nend = 2026-12-11T09:00:00Z\n")


def test_only_successful_deployments_of_the_window_count() -> None:
    now = datetime(2027, 1, 31, tzinfo=UTC)
    found: list[dict[str, Any]] = [
        {"created_at": "2027-01-30T10:00:00Z", "payload": {"commit": "c", "seconds": 240}},
        {"created_at": "2027-01-29T10:00:00Z", "payload": {"commit": "b"}},
        {"created_at": "2026-12-30T10:00:00Z", "payload": {"commit": "a", "seconds": 900}},
    ]
    assert deployment_seconds(found, now) == [240]


def test_average_per_application_and_over_all() -> None:
    text = deployment_figures({"sites": [100, 200], "dogbot": [600]})
    name = "outcome_fruehlux_deployment_avg30d_seconds"
    assert f'{name}{{app="sites"}} 150\n' in text
    assert f'{name}{{app="dogbot"}} 600\n' in text
    assert f'{name}{{app="all"}} 300\n' in text
    assert deployment_figures({"sites": [], "dogbot": []}) == ""


def test_the_recorded_rebuilds_are_valid(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(outcome_figures, "api", lambda path: [])
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    assert rebuilds(REBUILDS.read_text(encoding="utf-8"))
    assert main() == 0
    assert all(
        line.removeprefix("# TYPE ").startswith("outcome_fruehlux_")
        for line in capsys.readouterr().out.splitlines()
    )


def test_a_failed_request_prints_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(app: str) -> list[dict[str, Any]]:
        raise OSError

    monkeypatch.setattr(outcome_figures, "deployments", fail)
    with pytest.raises(OSError):
        main()
    assert capsys.readouterr().out == ""
