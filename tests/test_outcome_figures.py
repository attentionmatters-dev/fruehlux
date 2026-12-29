import pytest

from tools.outcome_figures import REBUILDS, figures, main, rebuilds

TWO = """
[[rebuild]]
start = 2026-12-11T10:00:00Z
end = 2026-12-11T11:00:00Z
[[rebuild]]
start = 2027-01-02T10:00:00Z
end = 2027-01-02T10:20:00Z
"""


def test_average_count_and_last_day() -> None:
    text = figures(rebuilds(TWO))
    assert "outcome_fruehlux_rebuild_avg_seconds 2400\n" in text
    assert "outcome_fruehlux_rebuild_count 2\n" in text
    assert "outcome_fruehlux_rebuild_last_timestamp_seconds 1798885200\n" in text


def test_no_rebuild_gives_no_series() -> None:
    assert figures(rebuilds("")) == ""


def test_an_end_before_the_start_is_an_error() -> None:
    with pytest.raises(ValueError, match="end is not after start"):
        rebuilds("[[rebuild]]\nstart = 2026-12-11T10:00:00Z\nend = 2026-12-11T09:00:00Z\n")


def test_the_recorded_rebuilds_are_valid(capsys: pytest.CaptureFixture[str]) -> None:
    assert rebuilds(REBUILDS.read_text(encoding="utf-8"))
    assert main() == 0
    assert all(
        line.removeprefix("# TYPE ").startswith("outcome_fruehlux_")
        for line in capsys.readouterr().out.splitlines()
    )
