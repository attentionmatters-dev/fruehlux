"""Checks for the open demo of klarflux.

The demo is public and has no sign-in. These tests guard what keeps that
harmless: it holds no secret, reaches nothing, and is a workload of its own,
apart from the application with real records.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "apps" / "klarflux-demo"


def one(name: str) -> dict[str, Any]:
    text = (DEMO / name).read_text(encoding="utf-8")
    documents: list[dict[str, Any]] = [d for d in yaml.safe_load_all(text) if d]
    (document,) = documents
    return document


def test_the_demo_is_delivered() -> None:
    apps = yaml.safe_load((REPO / "apps" / "kustomization.yaml").read_text(encoding="utf-8"))
    assert "klarflux-demo" in apps["resources"]


def test_the_demo_starts_the_demo_and_holds_no_secret() -> None:
    pod = one("deployment.yaml")["spec"]["template"]["spec"]
    (container,) = pod["containers"]
    assert "klarflux.hosted.public_demo:app" in container["command"]
    assert "env" not in container
    assert "envFrom" not in container
    assert pod["automountServiceAccountToken"] is False
    assert [v for v in pod["volumes"] if "secret" in v] == []
    listed = yaml.safe_load((DEMO / "kustomization.yaml").read_text(encoding="utf-8"))["resources"]
    assert not [name for name in listed if "sops" in name]


def test_the_demo_reaches_nothing_and_is_reached_by_the_ingress_only() -> None:
    policy = one("network-policy.yaml")["spec"]
    assert policy["podSelector"] == {"matchLabels": {"app": "klarflux-demo"}}
    assert set(policy["policyTypes"]) == {"Ingress", "Egress"}
    assert policy["egress"] == []
    (rule,) = policy["ingress"]
    (source,) = rule["from"]
    assert source["podSelector"] == {"matchLabels": {"app.kubernetes.io/name": "traefik"}}


def test_the_demo_has_no_sign_in_and_a_namespace_of_its_own() -> None:
    ingress = one("ingress.yaml")
    annotations = ingress["metadata"]["annotations"]
    assert "traefik.ingress.kubernetes.io/router.middlewares" not in annotations
    assert [rule["host"] for rule in ingress["spec"]["rules"]] == ["demo.klarflux.de"]
    assert ingress["metadata"]["namespace"] == "klarflux-demo"
    database = (REPO / "platform/database/network-policy.yaml").read_text(encoding="utf-8")
    assert "klarflux-demo" not in database
