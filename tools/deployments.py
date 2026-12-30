"""Record when a new version of an application answers at its public address (ADR-0025).

Usage, with ``GH_TOKEN`` and ``GITHUB_REPOSITORY`` set:

``python3 tools/deployments.py changed``
    Compares the image tags of the last commit with the one before and writes
    ``apps=<JSON list>`` to ``$GITHUB_OUTPUT``: every application that got the
    image of a newer commit. An image that was built again from the same commit
    and a revert to an older image are no new version and are left out.

``python3 tools/deployments.py record <app> <short commit>``
    Waits until ``/version`` of the application answers with the commit and
    records a GitHub deployment with the seconds since the commit reached the
    application's ``main``; without the answer it records a failure and ends
    with an error.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.update_image_tag import TAG, current_tag, is_newer

API = "https://api.github.com"
WAIT = timedelta(minutes=15)
PAUSE_SECONDS = 10


class App(NamedTuple):
    repository: str
    address: str


APPS = {
    "dogbot": App("attentionmatters-dev/dogbot", "https://app.wuffchat.de/version"),
    "sites": App("attentionmatters-dev/sites", "https://attentionmatters.dev/version"),
}


def new_commit(before: str, after: str) -> str | None:
    """The short commit of the tag ``after`` if it is a newer version than ``before``."""
    if not TAG.match(after) or not is_newer(after, before):
        return None
    commit = after.rsplit("-", 1)[1]
    return None if before.endswith(f"-{commit}") else commit


def changed(show: Callable[[str], str]) -> list[dict[str, str]]:
    """Applications with a new version; ``show`` returns a file at a revision."""
    found = []
    for app in APPS:
        path = f"apps/{app}/kustomization.yaml"
        before, after = (current_tag(show(f"{rev}:{path}")) for rev in ("HEAD^", "HEAD"))
        commit = new_commit(before, after)
        if commit:
            found.append({"app": app, "commit": commit})
    return found


def git_show(spec: str) -> str:
    return subprocess.run(["git", "show", spec], check=True, capture_output=True, text=True).stdout


def api(path: str, body: dict[str, Any] | None = None) -> Any:
    request = urllib.request.Request(
        f"{API}{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def answer(address: str) -> str:
    """What the address answers; empty while it cannot be reached."""
    try:
        with urllib.request.urlopen(address, timeout=10) as response:
            return str(response.read(100).decode("ascii", "replace")).strip()
    except OSError:
        return ""


def wait_for(address: str, commit: str) -> datetime | None:
    """The time at which the address answers with the commit, None after ``WAIT``."""
    end = time.monotonic() + WAIT.total_seconds()
    while time.monotonic() < end:
        if answer(address).startswith(commit):
            return datetime.now(UTC)
        time.sleep(PAUSE_SECONDS)
    return None


def record(app: str, commit: str) -> int:
    repository, address = APPS[app]
    details = api(f"/repos/{repository}/commits/{commit}")
    merged = datetime.fromisoformat(details["commit"]["committer"]["date"])
    live = wait_for(address, commit)
    payload: dict[str, Any] = {"commit": details["sha"]}
    if live:
        payload["seconds"] = round((live - merged).total_seconds())
    here = f"/repos/{os.environ['GITHUB_REPOSITORY']}/deployments"
    deployment = api(
        here,
        {
            "ref": "main",
            "environment": app,
            "auto_merge": False,
            "required_contexts": [],
            "payload": payload,
        },
    )
    state = "success" if live else "failure"
    api(f"{here}/{deployment['id']}/statuses", {"state": state, "environment_url": address})
    if live is None:
        print(f"::error::{address} does not answer with {commit} after {WAIT}.")
        return 1
    print(f"{app} {commit} live after {payload['seconds']} seconds")
    return 0


def main(argv: list[str]) -> int:
    if argv == ["changed"]:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"apps={json.dumps(changed(git_show))}\n")
        return 0
    if len(argv) == 3 and argv[0] == "record" and argv[1] in APPS:
        return record(argv[1], argv[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
