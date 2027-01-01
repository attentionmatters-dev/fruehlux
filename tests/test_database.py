"""Checks for the platform database (ADR-0042, ADR-0043).

Postgres holds personal data of the applications' users. These tests guard
that its images stay pinned, its containers limited and locked, that only the
copy job reaches it, and that the script for its secrets keeps the password of
the copies across runs.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO / "platform" / "database"
SCRIPT = REPO / "tools" / "encrypt_database_secrets.sh"


def documents(name: str) -> list[dict[str, Any]]:
    text = (ROOT / name).read_text(encoding="utf-8")
    return [d for d in yaml.safe_load_all(text) if d]


def kind(name: str, wanted: str) -> dict[str, Any]:
    return next(d for d in documents(name) if d["kind"] == wanted)


def pods() -> list[dict[str, Any]]:
    postgres: dict[str, Any] = kind("postgres.yaml", "StatefulSet")["spec"]["template"]["spec"]
    job = kind("copy.yaml", "CronJob")["spec"]["jobTemplate"]["spec"]
    copy: dict[str, Any] = job["template"]["spec"]
    return [postgres, copy]


def containers() -> list[dict[str, Any]]:
    return [c for pod in pods() for c in pod.get("initContainers", []) + pod["containers"]]


def test_every_file_is_listed() -> None:
    kustomization = documents("kustomization.yaml")[0]
    listed = set(kustomization["resources"])
    present = {p.name for p in ROOT.glob("*.yaml")} - {"kustomization.yaml"}
    assert listed == present
    scripts = {f"scripts/{p.name}" for p in (ROOT / "scripts").iterdir()}
    assert set(kustomization["configMapGenerator"][0]["files"]) == scripts


def test_images_are_pinned_by_digest() -> None:
    for container in containers():
        assert "@sha256:" in container["image"], container["name"]


def test_containers_are_limited_and_locked() -> None:
    for container in containers():
        assert "memory" in container["resources"]["limits"], container["name"]
        security = container["securityContext"]
        assert security["allowPrivilegeEscalation"] is False
        assert security["readOnlyRootFilesystem"] is True
        assert security["capabilities"]["drop"] == ["ALL"]
    for pod in pods():
        assert pod["securityContext"]["runAsNonRoot"] is True
        assert pod["automountServiceAccountToken"] is False


def test_postgres_is_not_reachable_from_outside_the_cluster() -> None:
    service = kind("postgres.yaml", "Service")["spec"]
    assert service.get("type", "ClusterIP") == "ClusterIP"
    assert not (ROOT / "ingress.yaml").exists()


def test_only_the_jobs_and_named_applications_reach_postgres() -> None:
    policies = documents("network-policy.yaml")
    policy = next(d for d in policies if d["metadata"]["name"] == "postgres")
    sources = [peer for rule in policy["spec"]["ingress"] for peer in rule["from"]]
    assert sources == [
        {"podSelector": {"matchLabels": {"app": "copy"}}},
        {"podSelector": {"matchLabels": {"app": "roles"}}},
        {
            "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "klarflux"}},
            "podSelector": {"matchLabels": {"app": "klarflux"}},
        },
        {
            "namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "klarflux"}},
            "podSelector": {"matchLabels": {"app": "klarflux-run"}},
        },
    ]
    assert set(policy["spec"]["policyTypes"]) == {"Ingress", "Egress"}


def test_the_copy_runs_every_hour_and_never_twice_at_once() -> None:
    spec = kind("copy.yaml", "CronJob")["spec"]
    minute, *rest = spec["schedule"].split()
    assert minute.isdigit() and rest == ["*", "*", "*", "*"]
    assert spec["concurrencyPolicy"] == "Forbid"


def test_an_unreadable_storage_box_stops_the_start_of_an_empty_database() -> None:
    fetch = (ROOT / "scripts" / "fetch.sh").read_text(encoding="utf-8")
    assert fetch.index("set -eu") < fetch.index("rclone lsf")
    assert "|| true" not in fetch


def test_the_database_is_not_delivered_before_its_secrets_exist() -> None:
    delivered = (REPO / "clusters" / "fruehlux" / "database.yaml").exists()
    secrets = all((ROOT / name).exists() for name in ("keys.sops.yaml", "storage-box.sops.yaml"))
    assert not delivered or secrets


STUBS = {
    "sops": 'cat "${@: -1}" | sed "s/^/enc /"',
    "ssh-keyscan": 'echo "[$5]:23 ssh-ed25519 AAAAkey"',
    "ssh-keygen": 'echo "256 ${FINGERPRINT} host (ED25519)"',
}
PUBLISHED = "SHA256:XqONwb1S0zuj5A1CDxpOSuD2hnAArV1A3wKY7Z3sdgM"


def run_script(tmp_path: Path, fingerprint: str = PUBLISHED) -> subprocess.CompletedProcess[str]:
    work = tmp_path / "repo"
    if not work.exists():
        (work / "tools").mkdir(parents=True)
        shutil.copy(SCRIPT, work / "tools")
        shutil.copy(SCRIPT.with_name("sops_lib.sh"), work / "tools")
        shutil.copy(REPO / ".sops.yaml", work)
        shutil.copytree(ROOT, work / "platform" / "database")
        for name in ("keys.sops.yaml", "storage-box.sops.yaml"):
            (work / "platform" / "database" / name).unlink(missing_ok=True)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        for name, body in STUBS.items():
            stub = bin_dir / name
            stub.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
            stub.chmod(0o755)
    env = {
        "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}",
        "FINGERPRINT": fingerprint,
        "STORAGE_BOX_HOST": "box.example",
        "STORAGE_BOX_USER": "user-sub1",
        "STORAGE_BOX_PASSWORD": 'pass "word": #1',
    }
    script = work / "tools" / "encrypt_database_secrets.sh"
    return subprocess.run([str(script)], env=env, capture_output=True, text=True, check=False)


def test_the_script_writes_and_lists_both_files(tmp_path: Path) -> None:
    result = run_script(tmp_path)
    assert result.returncode == 0, result.stderr
    database = tmp_path / "repo" / "platform" / "database"
    box = yaml.safe_load((database / "storage-box.sops.yaml").read_text().replace("enc ", ""))
    assert box["stringData"]["BOX_PASSWORD"] == 'pass "word": #1'
    assert box["stringData"]["KNOWN_HOSTS"] == "[box.example]:23 ssh-ed25519 AAAAkey"
    listed = yaml.safe_load((database / "kustomization.yaml").read_text())["resources"]
    assert {"keys.sops.yaml", "storage-box.sops.yaml"} <= set(listed)


def test_the_password_of_the_copies_survives_a_second_run(tmp_path: Path) -> None:
    run_script(tmp_path)
    keys = tmp_path / "repo" / "platform" / "database" / "keys.sops.yaml"
    first = keys.read_text()
    assert run_script(tmp_path).returncode == 0
    assert keys.read_text() == first
    kustomization = keys.with_name("kustomization.yaml").read_text()
    assert kustomization.count("keys.sops.yaml") == 1


def test_a_foreign_host_key_stops_the_script(tmp_path: Path) -> None:
    result = run_script(tmp_path, fingerprint="SHA256:other")
    assert result.returncode == 1
    assert not (tmp_path / "repo" / "platform" / "database" / "storage-box.sops.yaml").exists()


SCRIPTS = ["fetch.sh", "restore.sh", "dump.sh", "send.sh", "remote.sh", "wait.sh", "rehearse.sh"]


@pytest.mark.parametrize("name", SCRIPTS)
def test_scripts_are_valid_shell(name: str) -> None:
    subprocess.run(["sh", "-n", str(ROOT / "scripts" / name)], check=True)


def test_a_late_database_copy_alerts_also_when_no_copy_ever_succeeded() -> None:
    path = REPO / "monitoring/grafana/provisioning/alerting/database.yaml"
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    rule, rehearsal = rules["groups"][0]["rules"]
    assert rule["uid"] == "database-copy-late"
    assert 'cronjob="rehearsal"' in rehearsal["data"][0]["model"]["expr"]
    assert rehearsal["data"][1]["model"]["conditions"][0]["evaluator"]["params"] == [172800]
    expr = rule["data"][0]["model"]["expr"]
    assert "kube_cronjob_status_last_successful_time" in expr
    assert "or max(kube_cronjob_created" in expr
    # ADR-0043: an alert when the latest copy is older than two hours.
    assert rule["data"][1]["model"]["conditions"][0]["evaluator"]["params"] == [7200]
    job = kind("copy.yaml", "CronJob")
    assert f'namespace="{job["metadata"]["namespace"]}"' in expr
    assert f'cronjob="{job["metadata"]["name"]}"' in expr


def test_rclone_asks_for_the_kind_of_host_key_that_is_recorded() -> None:
    """The recorded key is Ed25519; another kind offered by the box fails the comparison."""
    remote = (ROOT / "scripts" / "remote.sh").read_text()
    script = (REPO / "tools" / "encrypt_database_secrets.sh").read_text()
    assert "ssh-keyscan -p 23 -t ed25519" in script
    assert "RCLONE_CONFIG_BOX_HOST_KEY_ALGORITHMS=ssh-ed25519" in remote


def test_the_copy_is_checked_for_being_complete_not_for_its_size() -> None:
    """The dump of an empty database is below 1000 bytes; its last line shows it is whole."""
    dump = (ROOT / "scripts" / "dump.sh").read_text()
    assert "dump complete" in dump
    assert "wc -c" not in dump


def waited(tmp_path: Path, refusals: int) -> subprocess.CompletedProcess[str]:
    """Run wait.sh with a Postgres that refuses the first connections."""
    tools = tmp_path / "bin"
    tools.mkdir()
    count = tmp_path / "count"
    count.write_text("0")
    ready = f'n=$(cat {count}); echo $((n + 1)) > {count}; [ "$n" -ge {refusals} ]'
    for name, body in (("pg_isready", ready), ("sleep", "true")):
        (tools / name).write_text(f"#!/bin/sh\n{body}\n")
        (tools / name).chmod(0o755)
    return subprocess.run(
        ["sh", "-eu", str(ROOT / "scripts" / "wait.sh")],
        env={"PATH": f"{tools}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_jobs_wait_for_postgres_instead_of_failing_at_once(tmp_path: Path) -> None:
    """A pod that has just started can be refused until the network policies apply to it."""
    result = waited(tmp_path, refusals=3)
    assert result.returncode == 0
    assert "reachable after 6 seconds" in result.stdout
    for name in ("dump.sh", "roles.sh"):
        assert ". /scripts/wait.sh" in (ROOT / "scripts" / name).read_text()


def test_the_wait_ends_after_a_minute(tmp_path: Path) -> None:
    result = waited(tmp_path, refusals=1000)
    assert result.returncode == 1
    assert "not reachable after 60 seconds" in result.stdout


def test_a_correction_reaches_a_pod_that_never_became_ready() -> None:
    """With OrderedReady a failed start keeps its old version until someone deletes the pod."""
    postgres = next(d for d in documents("postgres.yaml") if d["kind"] == "StatefulSet")
    assert postgres["spec"]["podManagementPolicy"] == "Parallel"
    assert postgres["metadata"]["annotations"]["kustomize.toolkit.fluxcd.io/force"] == "enabled"


def test_the_restore_is_rehearsed_every_night_without_touching_the_database() -> None:
    """What is not rehearsed does not count as solved: the latest copy is loaded for a test."""
    job = documents("rehearsal.yaml")[0]
    assert job["kind"] == "CronJob"
    assert len(job["spec"]["schedule"].split()) == 5
    pod = job["spec"]["jobTemplate"]["spec"]["template"]
    assert pod["metadata"]["labels"] == {"app": "rehearsal"}
    names = [c["name"] for c in pod["spec"]["initContainers"] + pod["spec"]["containers"]]
    assert names == ["fetch", "restore"]
    policies = documents("network-policy.yaml")
    policy = next(d for d in policies if d["metadata"]["name"] == "rehearsal")
    ports = {p["port"] for rule in policy["spec"]["egress"] for p in rule["ports"]}
    assert ports == {53, 23}
    script = (ROOT / "scripts" / "rehearse.sh").read_text()
    assert "listen_addresses=''" in script
    assert "--host postgres" not in script
