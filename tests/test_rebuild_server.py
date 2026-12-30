import json
from pathlib import Path
from typing import Any

import pytest

from tools import rebuild_server
from tools.rebuild_server import ALLOWED, main

KEY = "tailscale_tailnet_key.server"


class Hetzner:
    """Answers like the API and notes every changing call."""

    def __init__(self, snapshots: int = 1) -> None:
        self.changes: list[tuple[str, Any]] = []
        self.images = [{"id": 40 + i} for i in range(snapshots)]

    def __call__(self, method: str, path: str, body: Any = None) -> Any:
        assert any(allowed.fullmatch(f"{method} {path}") for allowed in ALLOWED)
        if method != "GET":
            self.changes.append((f"{method} {path}", body))
        if path.startswith("/servers?"):
            return {"servers": [{"id": 7}]}
        if path.startswith("/images?"):
            return {"images": self.images}
        if path.startswith("/actions/"):
            return {"action": {"status": "success", "command": "x"}}
        if path.endswith("create_image"):
            self.images.insert(0, {"id": 99})
            return {"action": {"id": 1, "command": "create_image"}, "image": {"id": 99}}
        return {"action": {"id": 2, "command": "rebuild_server"}}


@pytest.fixture
def hetzner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Hetzner:
    fake = Hetzner()
    monkeypatch.setattr(rebuild_server, "call", fake)
    monkeypatch.setattr(rebuild_server, "START", tmp_path / "start")
    monkeypatch.setattr(rebuild_server, "silent", lambda: [])
    return fake


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("DELETE", "/servers/7"),
        ("POST", "/servers"),
        ("POST", "/servers/7/actions/poweroff"),
        ("PUT", "/servers/7"),
        ("DELETE", "/primary_ips/3"),
        ("DELETE", "/images/1/../../servers/7"),
    ],
)
def test_no_operation_deletes_or_creates_a_server(method: str, path: str) -> None:
    with pytest.raises(PermissionError):
        rebuild_server.call(method, path)


def cloud_init(tmp_path: Path, text: str = "#cloud-config\nsecret\n") -> str:
    file = tmp_path / "cloud-init.yaml"
    file.write_text(text, encoding="utf-8")
    return str(file)


def test_rebuild_keeps_the_server_and_does_not_print_the_configuration(
    hetzner: Hetzner, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["rebuild", cloud_init(tmp_path)]) == 0
    ((call, body),) = hetzner.changes
    assert call == "POST /servers/7/actions/rebuild"
    assert body == {"image": "ubuntu-24.04", "user_data": "#cloud-config\nsecret\n"}
    assert "secret" not in capsys.readouterr().out


def test_without_a_snapshot_the_server_is_not_touched(hetzner: Hetzner, tmp_path: Path) -> None:
    hetzner.images = []
    assert main(["rebuild", cloud_init(tmp_path)]) == 1
    assert hetzner.changes == []


def test_a_broken_configuration_does_not_reach_the_server(hetzner: Hetzner, tmp_path: Path) -> None:
    assert main(["rebuild", cloud_init(tmp_path, "")]) == 1
    assert hetzner.changes == []


def test_check_stops_when_an_address_is_silent(
    hetzner: Hetzner, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert main(["check"]) == 0
    monkeypatch.setattr(rebuild_server, "silent", lambda: ["https://x.example/"])
    assert main(["check"]) == 1


def test_snapshot_restore_and_cleanup(hetzner: Hetzner) -> None:
    assert main(["snapshot"]) == 0
    assert main(["restore"]) == 0
    assert hetzner.changes[-1] == ("POST /servers/7/actions/rebuild", {"image": 99})
    assert main(["cleanup"]) == 0
    assert [c for c, _ in hetzner.changes[-2:]] == ["DELETE /images/99", "DELETE /images/40"]


def test_a_failed_action_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    failed = {"action": {"status": "error", "command": "rebuild", "error": {"code": "locked"}}}
    monkeypatch.setattr(rebuild_server, "call", lambda method, path: failed)
    with pytest.raises(RuntimeError, match="locked"):
        rebuild_server.finish({"id": 1, "command": "rebuild"})


@pytest.mark.parametrize(
    ("touched", "result"),
    [([KEY], 0), ([], 1), ([KEY, "hcloud_server.k3s"], 1)],
)
def test_the_plan_may_only_replace_the_key(tmp_path: Path, touched: list[str], result: int) -> None:
    changes = [{"address": a, "change": {"actions": ["delete", "create"]}} for a in touched]
    changes.append({"address": "hcloud_firewall.server", "change": {"actions": ["no-op"]}})
    file = tmp_path / "plan.json"
    file.write_text(json.dumps({"resource_changes": changes}), encoding="utf-8")
    assert main(["plan", str(file)]) == result


def test_wait_writes_the_record(
    hetzner: Hetzner, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rebuild_server.START.write_text("2027-01-02T10:00:00Z", encoding="utf-8")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setattr(rebuild_server, "now", lambda: "2027-01-02T10:12:00Z")
    assert main(["wait"]) == 0
    text = (tmp_path / "summary").read_text(encoding="utf-8")
    assert "start = 2027-01-02T10:00:00Z\nend = 2027-01-02T10:12:00Z\n" in text


def test_waiting_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    with pytest.raises(TimeoutError):
        rebuild_server.until(lambda: False, "x", seconds=0)


def test_wrong_arguments_show_the_usage() -> None:
    assert main([]) == 2
    assert main(["rebuild"]) == 2
