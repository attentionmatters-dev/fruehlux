"""fruehlux's own figures for the project page (docs/outcome-kpis.md).

Prints them in the Prometheus text format for the Pushgateway: the duration
and the day of the last rebuild, the average and the number of those recorded in
``docs/rebuilds.toml``, and the average deployment time of the last 30 days from
the GitHub deployments that ``tools/deployments.py`` records (ADR-0025).

Usage: ``python3 tools/outcome_figures.py``, with ``GH_TOKEN`` and
``GITHUB_REPOSITORY`` set
"""

from __future__ import annotations

import os
import sys
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.deployments import APPS, api

REBUILDS = Path(__file__).resolve().parent.parent / "docs" / "rebuilds.toml"
PREFIX = "outcome_fruehlux_rebuild_"
DEPLOYMENT = "outcome_fruehlux_deployment_avg30d_seconds"
WINDOW = timedelta(days=30)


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
    start, end = max(entries)
    values = {
        "last_seconds": (end - start).total_seconds(),
        "avg_seconds": average,
        "count": len(entries),
        "last_timestamp_seconds": end.timestamp(),
    }
    return "".join(
        f"# TYPE {PREFIX}{name} gauge\n{PREFIX}{name} {value:.0f}\n"
        for name, value in values.items()
    )


def deployment_seconds(deployments: list[dict[str, Any]], now: datetime) -> list[int]:
    """Seconds of every deployment of the window that went live."""
    return [
        d["payload"]["seconds"]
        for d in deployments
        if "seconds" in d["payload"] and now - datetime.fromisoformat(d["created_at"]) <= WINDOW
    ]


def deployment_figures(seconds: dict[str, list[int]]) -> str:
    """Average per application and over all deployments; no line without a deployment."""
    groups = {**seconds, "all": [s for values in seconds.values() for s in values]}
    lines = [
        f'{DEPLOYMENT}{{app="{app}"}} {sum(values) / len(values):.0f}\n'
        for app, values in groups.items()
        if values
    ]
    return f"# TYPE {DEPLOYMENT} gauge\n{''.join(lines)}" if lines else ""


def deployments(app: str) -> list[dict[str, Any]]:
    """The last 100 recorded deployments of the application, newest first."""
    repository = os.environ["GITHUB_REPOSITORY"]
    found: list[dict[str, Any]] = api(
        f"/repos/{repository}/deployments?environment={app}&per_page=100"
    )
    return found


def main() -> int:
    now = datetime.now(UTC)
    sys.stdout.write(figures(rebuilds(REBUILDS.read_text(encoding="utf-8"))))
    sys.stdout.write(
        deployment_figures({app: deployment_seconds(deployments(app), now) for app in APPS})
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
