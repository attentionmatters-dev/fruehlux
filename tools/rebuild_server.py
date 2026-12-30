"""Set up the running server again with Hetzner's *Rebuild* and measure the time (#268).

The server is kept: this script knows only the operations in ``ALLOWED``, and
none of them deletes or creates a server. Needs ``HCLOUD_TOKEN``.

Usage:

- ``check``: every public address answers and exactly one server exists.
- ``plan <plan.json>``: the Terraform plan replaces the Tailscale key and nothing else.
- ``snapshot``: takes a snapshot of the server as the way back and waits for it.
- ``rebuild <cloud-init file>``: replaces the content of the disk; notes the start time.
- ``wait``: waits until every public address answers; writes the record for
  ``docs/rebuilds.toml`` to the summary.
- ``restore``: rebuilds the server from the newest snapshot of this script.
- ``cleanup``: deletes the snapshots of this script.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

API = "https://api.hetzner.cloud/v1"
ALLOWED = (
    re.compile(r"GET /(servers|images|actions/\d+|images/\d+)(\?.*)?"),
    re.compile(r"POST /servers/\d+/actions/(create_image|rebuild)"),
    re.compile(r"DELETE /images/\d+"),
)
SERVER = "fruehlux-k3s"
IMAGE = "ubuntu-24.04"
LABEL = "purpose=rebuild-way-back"
ADDRESSES = (
    "https://attentionmatters.dev/",
    "https://wuffchat.de/",
    "https://app.wuffchat.de/healthz",
)
START = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "rebuild-start"
WAIT_SECONDS = 1800


def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    if not any(allowed.fullmatch(f"{method} {path}") for allowed in ALLOWED):
        raise PermissionError(f"{method} {path} is not an allowed operation")
    request = urllib.request.Request(
        f"{API}{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['HCLOUD_TOKEN']}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read()
    return json.loads(content) if content else {}


def until(done: Callable[[], bool], what: str, seconds: int = WAIT_SECONDS) -> None:
    end = time.monotonic() + seconds
    while not done():
        if time.monotonic() >= end:
            raise TimeoutError(f"{what}: not done after {seconds} seconds")
        time.sleep(5)


def finish(action: dict[str, Any]) -> None:
    """Wait for a Hetzner action; an error of the action is an error here."""

    def done() -> bool:
        state = call("GET", f"/actions/{action['id']}")["action"]
        if state["status"] == "error":
            raise RuntimeError(f"{state['command']} failed: {state['error']['code']}")
        return bool(state["status"] == "success")

    until(done, action["command"])


def server_id() -> int:
    servers = call("GET", f"/servers?name={SERVER}")["servers"]
    if len(servers) != 1:
        raise RuntimeError(f"expected one server {SERVER}, found {len(servers)}")
    return int(servers[0]["id"])


def answers(address: str) -> bool:
    """Whether the address answers without an error, with a valid certificate."""
    try:
        with urllib.request.urlopen(address, timeout=10):
            return True
    except OSError:
        return False


def silent() -> list[str]:
    return [address for address in ADDRESSES if not answers(address)]


def check() -> None:
    server_id()
    if missing := silent():
        raise RuntimeError(f"not answering before the rebuild: {', '.join(missing)}")


def plan(file: str) -> None:
    changes = json.loads(Path(file).read_text(encoding="utf-8")).get("resource_changes", [])
    touched = [c["address"] for c in changes if c["change"]["actions"] not in (["no-op"], ["read"])]
    if touched != ["tailscale_tailnet_key.server"]:
        raise RuntimeError(f"the plan changes more than the Tailscale key: {touched}")


def snapshots() -> list[dict[str, Any]]:
    """Finished snapshots of this script, newest first."""
    path = f"/images?type=snapshot&status=available&label_selector={LABEL}&sort=created:desc"
    found: list[dict[str, Any]] = call("GET", path)["images"]
    return found


def snapshot() -> None:
    key, value = LABEL.split("=")
    body = {"type": "snapshot", "description": "Way back of a rebuild", "labels": {key: value}}
    result = call("POST", f"/servers/{server_id()}/actions/create_image", body)
    finish(result["action"])
    image = result["image"]["id"]
    until(lambda: any(s["id"] == image for s in snapshots()), "snapshot")


def rebuild(cloud_init: str) -> None:
    if not snapshots():
        raise RuntimeError("no snapshot as the way back; the server is not touched")
    user_data = Path(cloud_init).read_text(encoding="utf-8")
    if not user_data.startswith("#cloud-config"):
        raise RuntimeError("the file is no cloud-init configuration; the server is not touched")
    server = server_id()
    START.write_text(now(), encoding="utf-8")
    body = {"image": IMAGE, "user_data": user_data}
    finish(call("POST", f"/servers/{server}/actions/rebuild", body)["action"])


def restore() -> None:
    found = snapshots()
    if not found:
        raise RuntimeError("no snapshot to restore")
    body = {"image": found[0]["id"]}
    finish(call("POST", f"/servers/{server_id()}/actions/rebuild", body)["action"])
    until(lambda: not silent(), "public addresses")


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def wait() -> None:
    until(lambda: not silent(), "public addresses")
    record = f"[[rebuild]]\nstart = {START.read_text(encoding='utf-8')}\nend = {now()}\n"
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write(f"## Record for docs/rebuilds.toml\n```toml\n{record}```\n")
    print(record)


def cleanup() -> None:
    for image in snapshots():
        call("DELETE", f"/images/{image['id']}")


COMMANDS: dict[str, tuple[int, Callable[..., None]]] = {
    "check": (0, check),
    "plan": (1, plan),
    "snapshot": (0, snapshot),
    "rebuild": (1, rebuild),
    "wait": (0, wait),
    "restore": (0, restore),
    "cleanup": (0, cleanup),
}


def main(argv: list[str]) -> int:
    count, command = COMMANDS.get(argv[0] if argv else "", (-2, check))
    if len(argv) - 1 != count:
        print(__doc__)
        return 2
    try:
        command(*argv[1:])
    except urllib.error.HTTPError as error:
        print(f"::error::Hetzner answers HTTP {error.code}")
        return 1
    except (RuntimeError, TimeoutError) as error:
        print(f"::error::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
