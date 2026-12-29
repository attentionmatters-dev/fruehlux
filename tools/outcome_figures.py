"""fruehlux's own figures for the project page (docs/outcome-kpis.md).

Reads the recorded rebuilds from ``docs/rebuilds.toml`` and prints the average
duration, the number of rebuilds and the day of the last one in the Prometheus
text format for the Pushgateway.

Usage: ``python3 tools/outcome_figures.py``
"""

from __future__ import annotations

import sys
import tomllib
from datetime import datetime
from pathlib import Path

REBUILDS = Path(__file__).resolve().parent.parent / "docs" / "rebuilds.toml"
PREFIX = "outcome_fruehlux_rebuild_"


def rebuilds(text: str) -> list[tuple[datetime, datetime]]:
    """Start and end of every rebuild; an end that is not after its start is an error."""
    found = [(r["start"], r["end"]) for r in tomllib.loads(text).get("rebuild", [])]
    for start, end in found:
        if end <= start:
            raise ValueError(f"rebuild of {start}: end is not after start")
    return found


def figures(entries: list[tuple[datetime, datetime]]) -> str:
    if not entries:
        return ""
    average = sum((end - start).total_seconds() for start, end in entries) / len(entries)
    values = {
        "avg_seconds": average,
        "count": len(entries),
        "last_timestamp_seconds": max(end for _, end in entries).timestamp(),
    }
    return "".join(
        f"# TYPE {PREFIX}{name} gauge\n{PREFIX}{name} {value:.0f}\n"
        for name, value in values.items()
    )


def main() -> int:
    sys.stdout.write(figures(rebuilds(REBUILDS.read_text(encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
