"""Checks for the sign-in (ADR-0041) and klarflux as an application.

klarflux trusts the e-mail address the sign-in passes on. These tests guard
that every route to it passes the sign-in, that only the ingress reaches it,
that nothing is delivered before its secrets exist, and that the scripts for
the secrets keep the database password across runs.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "apps" / "klarflux"
SIGN_IN = REPO / "platform" / "sign-in"
DATABASE = REPO / "platform" / "database"
HOST = "app.klarflux.de"


def documents(path: Path) -> list[dict[str, Any]]:
    return [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]


def one(path: Path) -> dict[str, Any]:
    (document,) = documents(path)
    return document


def test_every_route_to_klarflux_passes_the_sign_in() -> None:
    ingress = one(APP / "ingress.yaml")
    middleware = one(SIGN_IN / "middleware.yaml")
    name = f"{middleware['metadata']['namespace']}-{middleware['metadata']['name']}@kubernetescrd"
    annotations = ingress["metadata"]["annotations"]
    assert annotations["traefik.ingress.kubernetes.io/router.middlewares"] == name
    assert [rule["host"] for rule in ingress["spec"]["rules"]] == [HOST]
    assert middleware["spec"]["forwardAuth"]["authResponseHeaders"] == ["X-Auth-Request-Email"]


def test_only_the_alert_inbox_is_reachable_without_the_sign_in() -> None:
    middleware, ingress = documents(APP / "alerts.yaml")
    assert middleware["spec"]["headers"]["customRequestHeaders"] == {"X-Auth-Request-Email": ""}
    name = f"{middleware['metadata']['namespace']}-{middleware['metadata']['name']}@kubernetescrd"
    annotations = ingress["metadata"]["annotations"]
    assert annotations == {"traefik.ingress.kubernetes.io/router.middlewares": name}
    (rule,) = ingress["spec"]["rules"]
    assert rule["host"] == HOST
    assert [(p["path"], p["pathType"]) for p in rule["http"]["paths"]] == [
        ("/inbound/alerts", "Exact")
    ]


def test_the_sign_in_answers_under_the_domain_of_the_application() -> None:
    ingress = one(SIGN_IN / "ingress.yaml")
    (rule,) = ingress["spec"]["rules"]
    assert rule["host"] == HOST
    assert [p["path"] for p in rule["http"]["paths"]] == ["/oauth2"]


def test_the_start_page_offers_the_demo_and_the_sign_in() -> None:
    page = (SIGN_IN / "pages" / "sign_in.html").read_text(encoding="utf-8")
    assert 'href="https://demo.klarflux.de/"' in page
    assert 'href="{{.ProxyPrefix}}/start?rd={{.Redirect}}"' in page
    assert "<script" not in page and "http://" not in page
    # A link, not a form: the browser applies form-action to every redirect of the
    # sign-in as well, and Google decides over which hosts it goes.
    assert "default-src 'none'" in page and "form-action 'none'" in page
    assert "<form" not in page
    release = [d for d in documents(SIGN_IN / "oauth2-proxy.yaml") if d["kind"] == "HelmRelease"][0]
    values = release["spec"]["values"]
    assert 'custom_templates_dir = "/pages"' in values["config"]["configFile"]
    assert "skip_provider_button = false" in values["config"]["configFile"]
    digest = hashlib.sha256(page.encode("utf-8")).hexdigest()[:12]
    assert values["podAnnotations"]["fruehlux/start-page"] == digest


def test_only_the_ingress_reaches_klarflux() -> None:
    policy = one(APP / "network-policy.yaml")
    (rule,) = policy["spec"]["ingress"]
    (source,) = rule["from"]
    assert source["namespaceSelector"]["matchLabels"] == {
        "kubernetes.io/metadata.name": "kube-system"
    }
    assert source["podSelector"]["matchLabels"] == {"app.kubernetes.io/name": "traefik"}
    assert set(policy["spec"]["policyTypes"]) == {"Ingress", "Egress"}


def test_the_container_is_locked_and_limited() -> None:
    pod = one(APP / "deployment.yaml")["spec"]["template"]["spec"]
    (container,) = pod["containers"]
    security = container["securityContext"]
    assert security["allowPrivilegeEscalation"] is False
    assert security["readOnlyRootFilesystem"] is True
    assert security["capabilities"]["drop"] == ["ALL"]
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert {"cpu", "memory"} <= set(container["resources"]["limits"])


def test_nothing_is_delivered_before_its_secrets_exist() -> None:
    apps = yaml.safe_load((REPO / "apps" / "kustomization.yaml").read_text(encoding="utf-8"))
    app_delivered = "klarflux" in apps["resources"]
    app_secrets = all((APP / n).exists() for n in ("secret.sops.yaml", "database.sops.yaml"))
    assert not app_delivered or app_secrets
    sign_in_delivered = (REPO / "clusters" / "fruehlux" / "sign-in.yaml").exists()
    assert not sign_in_delivered or (SIGN_IN / "secret.sops.yaml").exists()
    assert not app_delivered or sign_in_delivered


def test_the_roles_job_reads_one_password_per_application() -> None:
    job = one(DATABASE / "roles.yaml")
    assert job["metadata"]["annotations"]["kustomize.toolkit.fluxcd.io/force"] == "enabled"
    volumes = {v["name"]: v for v in job["spec"]["template"]["spec"]["volumes"]}
    sources = [s["secret"]["name"] for s in volumes["roles"]["projected"]["sources"]]
    assert sources == ["role-klarflux"]
    subprocess.run(["sh", "-n", str(DATABASE / "scripts" / "roles.sh")], check=True)


def workspace(tmp_path: Path) -> Path:
    work = tmp_path / "repo"
    if work.exists():
        return work
    (work / "tools").mkdir(parents=True)
    for name in ("sops_lib.sh", "encrypt_klarflux_secrets.sh", "encrypt_sign_in_secrets.sh"):
        shutil.copy(REPO / "tools" / name, work / "tools")
    shutil.copy(REPO / ".sops.yaml", work)
    for folder in (APP, SIGN_IN, DATABASE):
        target = work / folder.relative_to(REPO)
        shutil.copytree(folder, target)
        for encrypted in target.glob("*.sops.yaml"):
            encrypted.unlink()
    stub = tmp_path / "bin" / "sops"
    stub.parent.mkdir()
    stub.write_text('#!/usr/bin/env bash\ncat "${@: -1}" | sed "s/^/enc /"\n', encoding="utf-8")
    stub.chmod(0o755)
    return work


def run(tmp_path: Path, script: str, **values: str) -> subprocess.CompletedProcess[str]:
    work = workspace(tmp_path)
    env = {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", **values}
    command = [str(work / "tools" / script)]
    return subprocess.run(command, env=env, capture_output=True, text=True, check=False)


def plain(path: Path) -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load(path.read_text().replace("enc ", ""))
    return document


def test_the_klarflux_script_gives_app_and_database_the_same_password(tmp_path: Path) -> None:
    result = run(tmp_path, "encrypt_klarflux_secrets.sh", KLARFLUX_INVITED="a@example.org")
    assert result.returncode == 0, result.stderr
    work = tmp_path / "repo"
    url = plain(work / "apps/klarflux/database.sops.yaml")["stringData"]["KLARFLUX_DATABASE_URL"]
    role = plain(work / "platform/database/role-klarflux.sops.yaml")["stringData"]["klarflux"]
    assert url == f"postgresql+psycopg://klarflux:{role}@postgres.database:5432/klarflux"
    secret = plain(work / "apps/klarflux/secret.sops.yaml")["stringData"]
    assert secret == {"KLARFLUX_INVITED": "a@example.org"}
    listed = yaml.safe_load((work / "apps/klarflux/kustomization.yaml").read_text())["resources"]
    assert {"secret.sops.yaml", "database.sops.yaml"} <= set(listed)
    assert 'secrets-updated: "never"' not in (work / "apps/klarflux/deployment.yaml").read_text()


def test_the_alerts_go_to_the_first_invited_address(tmp_path: Path) -> None:
    script = "encrypt_klarflux_secrets.sh"
    short = run(tmp_path, script, KLARFLUX_INVITED="a@example.org", KLARFLUX_ALERTS_TOKEN="x" * 31)
    assert short.returncode != 0
    result = run(
        tmp_path,
        "encrypt_klarflux_secrets.sh",
        KLARFLUX_INVITED="a@example.org,b@example.org",
        KLARFLUX_ALERTS_TOKEN="x" * 32,
        KLARFLUX_ORS_API_KEY="route-key",
        KLARFLUX_OPENAI_API_KEY="second-model-key",
    )
    assert result.returncode == 0, result.stderr
    secret = plain(tmp_path / "repo" / "apps/klarflux/secret.sops.yaml")["stringData"]
    assert secret["KLARFLUX_ALERTS_TOKEN"] == "x" * 32
    assert secret["KLARFLUX_ALERTS_USER"] == "a@example.org"
    assert secret["KLARFLUX_ORS_API_KEY"] == "route-key"
    assert secret["KLARFLUX_OPENAI_API_KEY"] == "second-model-key"


def test_the_database_password_survives_a_second_run(tmp_path: Path) -> None:
    run(tmp_path, "encrypt_klarflux_secrets.sh", KLARFLUX_INVITED="a@example.org")
    role = tmp_path / "repo" / "platform/database/role-klarflux.sops.yaml"
    first = role.read_text()
    again = run(tmp_path, "encrypt_klarflux_secrets.sh", KLARFLUX_INVITED="b@example.org")
    assert again.returncode == 0, again.stderr
    assert role.read_text() == first
    secret = plain(tmp_path / "repo" / "apps/klarflux/secret.sops.yaml")
    assert secret["stringData"]["KLARFLUX_INVITED"] == "b@example.org"


def test_the_sign_in_script_writes_the_three_values_and_restarts(tmp_path: Path) -> None:
    result = run(
        tmp_path,
        "encrypt_sign_in_secrets.sh",
        GOOGLE_CLIENT_ID="id.apps.example",
        GOOGLE_CLIENT_SECRET='se"cret',
    )
    assert result.returncode == 0, result.stderr
    work = tmp_path / "repo" / "platform" / "sign-in"
    data = plain(work / "secret.sops.yaml")["stringData"]
    assert data["client-id"] == "id.apps.example"
    assert data["client-secret"] == 'se"cret'
    assert len(data["cookie-secret"]) == 32
    listed = yaml.safe_load((work / "kustomization.yaml").read_text())["resources"]
    assert "secret.sops.yaml" in listed
    assert 'secrets-updated: "never"' not in (work / "oauth2-proxy.yaml").read_text()


def test_the_address_is_probed_at_the_page_a_visitor_reaches_without_signing_in() -> None:
    config = yaml.safe_load((REPO / "monitoring" / "prometheus" / "prometheus.yml").read_text())
    (job,) = [job for job in config["scrape_configs"] if job["job_name"] == "blackbox-https"]
    assert f"https://{HOST}/oauth2/sign_in" in job["static_configs"][0]["targets"]


def test_the_run_uses_the_image_of_the_application_and_nothing_reaches_it() -> None:
    job, policy = documents(APP / "run.yaml")
    assert (job["kind"], job["spec"]["concurrencyPolicy"]) == ("CronJob", "Forbid")
    assert job["spec"]["schedule"] == "0 6,12,18 * * *"
    assert job["spec"]["timeZone"] == "Europe/Berlin"
    template = job["spec"]["jobTemplate"]["spec"]["template"]
    (container,) = template["spec"]["containers"]
    app = one(APP / "deployment.yaml")["spec"]["template"]["spec"]["containers"][0]
    assert container["image"] == app["image"]
    assert container["envFrom"] == app["envFrom"]
    assert container["command"] == ["python", "-m", "klarflux.hosted.job"]
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert template["spec"]["automountServiceAccountToken"] is False
    assert policy["spec"]["podSelector"]["matchLabels"] == template["metadata"]["labels"]
    assert set(policy["spec"]["policyTypes"]) == {"Ingress", "Egress"}
    assert "ingress" not in policy["spec"]


def test_a_run_that_keeps_failing_alerts_after_the_longest_gap_of_the_schedule() -> None:
    path = REPO / "monitoring/grafana/provisioning/alerting/applications.yaml"
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))["groups"]
    rule = next(r for g in rules for r in g["rules"] if r["uid"] == "klarflux-app-run-late")
    (job, _policy) = documents(APP / "run.yaml")
    expr = rule["data"][0]["model"]["expr"]
    assert f'namespace="{job["metadata"]["namespace"]}"' in expr
    assert f'cronjob="{job["metadata"]["name"]}"' in expr
    assert "or max(kube_cronjob_created" in expr
    # The longest gap between two runs is twelve hours, from 18 to 6 o'clock.
    assert rule["data"][1]["model"]["conditions"][0]["evaluator"]["params"] == [14 * 3600]
