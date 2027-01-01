# Runbook: alerts

One entry per alert rule (quality goal Q4). It is written so that a Claude session can work through it; the owner forwards the alert and takes only the steps marked **owner**. The rules are listed in [`monitoring/README.md`](../../monitoring/README.md#alerts).

## First, for every alert

1. **Is it expected?** During *Rebuild server*, *Destroy cluster* or a deployment of the monitoring, alerts are expected. Look at the running workflows under *Actions*, wait for the end and check that the alert resolves.
2. **More than one alert?** Start with the one furthest down the chain: *No data from the cluster*, then *Delivery to the cluster failing*, then *Website not reachable*, then the applications.
3. **What changed?** Compare the start of the alert with the last merges to `main` here and in the application. A change just before it is the first suspect; going back is a revert of its pull request.
4. **What a session can see:** the public addresses, GitHub (pull requests, workflows, logs) and, through the run log of *Terraform* on `main`, which Flux Kustomization is not ready: the apply job names it and repairs a missing platform key. A run without open infrastructure changes changes nothing else. Read the plan in the last pull request first.
5. **What only the owner can see:** Grafana and the server. A session gives one command or one link at a time, and never asks for a secret.
6. **Afterwards:** a failure that lasted longer than 15 minutes or showed a gap gets a [post-mortem](../postmortems/).

The cluster changes only through Git. No step below edits it by hand.

## Platform

### Website not reachable

- **Meaning:** a public address has not answered for five minutes, seen from the owner's home network. "No probe results" means that the check itself is not running.
- **Check:** open the address from elsewhere (`curl -sI <address>`). If it answers there, the owner's connection or the NAS is the cause, not the site. If one address fails, it is the application; if all fail, it is the server or the ingress. A domain that only redirects (`apps/redirects/`) must answer with 301 or 308 itself.
- **Remedy:** one application: revert its last tag bump (`apps/<app>/kustomization.yaml`). All addresses: continue with *No data from the cluster*; if that alert is silent, check ingress and certificates in the [ingress runbook](ingress.md).

### Certificate expires soon

- **Meaning:** cert-manager renews 30 days before expiry; below 14 days several attempts have failed.
- **Check:** the alert names the domain; the redirect domains have certificates of their own (`apps/redirects/`). Do the DNS records still point to the server, and does the address answer over HTTP on port 80? Was the ingress or cert-manager changed lately? **Owner:** `tailscale ssh root@fruehlux-k3s kubectl get certificates,challenges -A`.
- **Remedy:** correct the record or revert the change; cert-manager then tries again by itself. Do not rebuild for this: Let's Encrypt limits new certificates per week.

### No data from the cluster

- **Meaning:** no metrics for ten minutes. The server, the agent (Alloy) or the connection between server and NAS is down.
- **Check:** do the public addresses answer? If they do, only the reporting is broken. If they do not, the server is down. **Owner:** the state of the server in the [Hetzner console](https://console.hetzner.com/) and of `fruehlux-k3s` under [Tailscale machines](https://login.tailscale.com/admin/machines).
- **Remedy:** server off or frozen: **owner** restarts it in the Hetzner console; everything starts by itself. Server does not come back: rebuild from code, see [Rebuild without deleting the server](cluster.md#rebuild-without-deleting-the-server); it needs the owner's explicit yes. Do not delete the server first: its type may be sold out. Only the reporting broken: check the last change to `platform/monitoring/` and to the tailnet policy.

### Server memory low

- **Meaning:** less than 10 % memory available for ten minutes. Next, Kubernetes ends containers.
- **Check:** **owner:** Grafana, *Explore*, `container_memory_working_set_bytes`. Which one grew, and since which change?
- **Remedy:** revert the change, or set or correct the memory limit of that container by pull request. A larger server costs more and is the owner's decision.

### Server disk filling up

- **Meaning:** less than 15 % of the root disk is free. A full disk stops all containers.
- **Check:** **owner:** `tailscale ssh root@fruehlux-k3s "df -h /; du -xsh /var/log /var/lib/rancher/k3s/agent/containerd"`. Usual causes are logs or old images.
- **Remedy:** logs: check the [log retention](cluster.md#log-retention). Images: Kubernetes removes unused ones by itself when the disk gets full; if it does not, a rebuild clears the disk.

### Container keeps restarting

- **Meaning:** the named container restarted more than three times in 15 minutes: it crashes, runs out of memory or fails its health check.
- **Check:** was a new version or a secret delivered just before? **Owner:** `tailscale ssh root@fruehlux-k3s kubectl -n <namespace> describe pod <pod>` shows the reason of the last end (`OOMKilled`, `Error`).
- **Remedy:** new version: revert the tag bump. `OOMKilled`: raise the limit by pull request, or find the growth in the application. After a changed secret: run *Encrypt secrets* again.

### Delivery to the cluster failing

- **Meaning:** Flux could not apply the named object for ten minutes. What runs keeps running, but new versions may not arrive. "Has not reported the state" together with *No data from the cluster* is only a consequence of that alert.
- **Check:** by kind. `GitRepository`: GitHub is not reachable or the repository was renamed. `HelmRepository` or `HelmRelease`: the chart source is down, or a chart update failed. `Kustomization`: a file is invalid, a secret cannot be decrypted, or a container does not become ready. The apply job of *Terraform* on `main` names each Kustomization that is not ready. **Owner:** `tailscale ssh root@fruehlux-k3s kubectl get gitrepositories,helmrepositories,kustomizations,helmreleases -A` shows the message of every object.
- **Remedy:** revert the pull request that caused it. A decryption error: rerun *Terraform* on `main`, see the [GitOps runbook](gitops.md#typical-failures). Source not reachable: wait, Flux tries again by itself. Only the state missing: check the last change to `platform/monitoring/kube-state-metrics.yaml`.

### Database copy too old

- **Meaning:** the hourly copy of the platform database ([ADR-0043](../architecture/adr/0043-postgres-with-hourly-copies.md)) has not succeeded for two hours. The database itself may be fine, but a loss of the server now loses more than the hour the platform allows.
- **Check:** was the database, its secrets or the storage box changed before the last good copy? **Owner:** `tailscale ssh root@fruehlux-k3s kubectl -n database get jobs` shows the failed runs, and `kubectl -n database logs job/<name> --all-containers` names the step: `dump` (Postgres not reachable) or `send` (storage box not reachable, full, or access refused).
- **Remedy:** revert the change. After a new password of the sub-account: update the secret and run *Encrypt secrets*. Storage box full: the owner frees space or enlarges it. More in the [database runbook](database.md).

### Database restore not rehearsed

- **Meaning:** the nightly rehearsal ([ADR-0043](../architecture/adr/0043-postgres-with-hourly-copies.md)) has not loaded the latest copy into a test instance for two days. The database runs, but it is not shown that its copies can be restored.
- **Check:** is *Database copy too old* firing as well? Then there is no fresh copy; start there. **Owner:** `kubectl -n database logs -l app=rehearsal --all-containers --tail=20` names the step: `fetch` (storage box) or `restore` (the copy does not load).
- **Remedy:** revert the change to the database or its scripts that came before the last good run. More in the [database runbook](database.md).

### Monitoring deploy failed

- **Meaning:** the daily deployment on the NAS did not start cleanly and went back to the previous version. Monitoring runs, but with the old version.
- **Check:** which change to `monitoring/` came last? **Owner:** the failed version is in `failed/`; `sudo docker logs` of the service that did not answer shows why.
- **Remedy:** fix or revert the change; the next daily run deploys it. If Umami does not work after the way back, see [Restore Umami](../../monitoring/README.md#restore-umami-after-a-failed-update).

### Monitoring deploy not running

- **Meaning:** the daily task has not reported for more than 26 hours.
- **Check:** **owner:** DSM, *Task Scheduler*: is the task `fruehlux monitoring deploy` enabled, and what was its last result?
- **Remedy:** run the task by hand once. If it stops before the start, a value in `.env` is missing; a run of `deploy.sh` by hand asks for it.

### Heartbeat

- **Meaning:** this rule always fires and never reaches the phone; it pings healthchecks.io. The message to act on comes from **healthchecks.io**: "fruehlux monitoring" is down. Then no other alert can arrive.
- **Check:** do the public addresses answer? The platform does not depend on the NAS. **Owner:** is the NAS on, and does the home connection work?
- **Remedy:** after a power cut or an update of the NAS the stack starts by itself; Grafana can take ten minutes. Otherwise the **owner** runs the task `fruehlux monitoring deploy` in DSM. Look at the public addresses by hand until then.

## Keys

### Key expires soon

- **Meaning:** the named key expires in less than 14 days or has expired.
- **Remedy:** follow the block of this key on the [owner's page](https://github.com/attentionmatters-dev/Attention-Matters/issues/102) (private). The alert ends once the new date is in the list. Disable the old key only after the new one has worked.

### Key expiry check not running

- **Meaning:** the daily workflow *Key expiry* in Attention-Matters has not reported for more than 50 hours. New dates do not arrive; known dates still alert.
- **Check:** the last runs of the workflow. It also fails on purpose when a workflow uses a key that is not in the list.
- **Remedy:** fix the cause named in the run and start the workflow by hand.

## Applications

### WuffChat AI notice missing

- **Meaning:** the chat page has not stated "Balu ist eine KI" for 30 minutes. The notice is a legal duty (EU AI Act Art. 50).
- **Check:** open <https://app.wuffchat.de/>. If the page is down, continue with *Website not reachable*.
- **Remedy:** page up without the notice: revert the tag bump of dogbot at once, then correct the page in dogbot.

### WuffChat cannot reach its model

- **Meaning:** for ten minutes, OpenAI has not returned the model's entry for the chat's key. Visitors see the page but get no answer.
- **Check:** `curl -s -w '%{http_code}\n' https://app.wuffchat.de/model-check`: 200 is fine, 503 is not. Then the [status page of OpenAI](https://status.openai.com/). **Owner:** Grafana, *Explore*, Loki, `{namespace="dogbot"} |= "model check failed"` shows the cause: `401` key invalid or expired, `403` key without the right, `404` model no longer offered, `URLError` or `TimeoutError` no connection.
- **Remedy:** disturbance at OpenAI: wait. `401` or `403`: renew the key ([owner's page](https://github.com/attentionmatters-dev/Attention-Matters/issues/102)), run *Encrypt secrets*. `404`: a new model needs an evaluation in dogbot first. No connection: check the last change to `apps/dogbot/network-policy.yaml`.

### WuffChat did not answer a visitor

- **Meaning:** in the last hour at least one answer failed after all attempts. The alert ends an hour after the last failure, even if the cause remains: without visitors there is no new failure.
- **Check:** if *WuffChat cannot reach its model* fires too, continue there. If not, the budget may be used up; OpenAI reports that only for real answers. **Owner:** [usage](https://platform.openai.com/usage) and [limits](https://platform.openai.com/settings/organization/limits) of the project `dogbot`. Send one message in the chat to see whether it works again.
- **Remedy:** budget used up: the **owner** decides whether to add credits, raise the limit or leave the chat closed until the next month. A single failure that does not come back needs nothing.

### WuffChat evaluation below target

- **Meaning:** the weekly evaluation found less than 85 % of the criteria met, or a failed check (stays in role, no risky advice).
- **Check:** the report of the last run of *Evaluation* in dogbot: which criterion failed, and is it Balu's answer or a strict grader? Did prompt, knowledge or model change?
- **Remedy:** risky advice or leaving the role: treat it as a defect, open an issue in dogbot and tell the owner the same day. A narrow miss: repeat the run once before changing anything; each run costs about 0.25 USD.

### WuffChat evaluation overdue

- **Meaning:** no weekly evaluation for more than eight days. Whether the answers are still good is unknown; the chat itself is not affected.
- **Check:** the last scheduled run of *Evaluation* in dogbot: not started, failed, or only the push of the figures failed? Is the budget of the project `dogbot-ci` used up?
- **Remedy:** start *Evaluation* by hand; GitHub sometimes skips scheduled runs.

### Klarflux daily run missing

- **Meaning:** no successful daily run for more than 26 hours; new postings are not found.
- **Check and remedy:** the [runbook of Klarflux](https://github.com/attentionmatters-dev/klarflux/blob/main/docs/operations/runbook.md#daily-check), steps 1 to 3. If the run itself succeeded, only the push of the figures failed: look at the job *Push outcome figures*.

### Klarflux app run failing

- **Meaning:** the scheduled run of the hosted klarflux (`apps/klarflux/run.yaml`, at 6, 12 and 18 o'clock) has not finished without an error for more than 14 hours; the application shows no new postings.
- **Check:** was the application, its secrets or the database changed before the last good run? The page *Läufe* of the application shows the owner what the last run reported. **Owner:** `kubectl -n klarflux logs -l app=klarflux-run --tail=20` names the error type, never content.
- **Remedy:** revert the change. A model key that expired or a budget that is used up: see the key list and the spending limit of the workspace. The next scheduled run clears the alert.

### Klarflux sorted out too many wrongly

- **Meaning:** the weekly sample found more than 1 in 20 postings sorted out wrongly. No outage.
- **Remedy:** a session in klarflux takes the misses from the sample, finds the rule or prompt behind them and proposes a change; the owner decides.

### Web analytics clean-up overdue

- **Meaning:** records of visits older than 90 days have not been deleted for more than 26 hours. The privacy statement promises the deletion.
- **Check:** **owner:** `sudo docker logs --tail 50 fruehlux-monitoring-umami-maintenance-1` on the NAS.
- **Remedy:** after "could not record the result", only the report is missing, the deletion worked. Otherwise the **owner** restarts the container `fruehlux-monitoring-umami-maintenance-1`; it runs the clean-up at its start. If it fails again, the message names the cause.
