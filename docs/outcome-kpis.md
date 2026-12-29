# Outcome KPIs

fruehlux in its double role: as the platform it collects and publishes the figures of every application (ADR-0033, ADR-0034); as a product it has KPIs of its own, defined here and shown on its project page on attentionmatters.dev.

## Delivery (DORA)

| KPI | Definition | Source |
| --- | --- | --- |
| Deployment frequency | Merged deployment pull requests per day; since start and 30-day average | GitHub API |
| Deployment time (change lead time) | Change merged on the application's main branch until the new version answers, 30-day average; an image built again from the same commit does not count | GitHub deployments recorded by `tools/deployments.py` ([ADR-0025](architecture/adr/0025-deliver-new-versions-immediately.md)) |
| Change failure rate | Share of deployments followed within one hour by a failed availability probe or a revert | Blackbox probes, GitHub API |
| Rebuild time (recovery time actual) | From the old server stopping to every public address answering again, average of the recorded rebuilds | [`rebuilds.toml`](rebuilds.toml), `tools/outcome_figures.py` |
| Time to restore | Duration from the first failed probe to the first successful one | Blackbox probes |

## Healthy operation

| KPI | Definition | Source |
| --- | --- | --- |
| Availability | Share of successful probes of the public addresses from outside, 30 days | Blackbox exporter on the Synology |
| Response time | Median and 95th percentile of the probes | Blackbox exporter |
| Utilisation | CPU and memory of the server, average and peak | node-exporter |
| Cost | Monthly price of the server | Terraform variables |

## Public selection (owner, 2026-12-29)

The project page shows four measured values, each with its target and the norm behind it. A value without data is left out.

| Figure | Target | Norm |
| --- | --- | --- |
| **Availability:** share of successful probes of the public addresses, last 30 days | ≥ 99 % | ISO/IEC 25010, availability |
| **Rebuild:** average duration of a rebuild from code | ≤ 60 min (O5 of ADR-0029) | ISO/IEC 25010, recoverability |
| **Deployment:** average of 30 days, from merge until the new version answers | ≤ 10 min | DORA, change lead time |
| **Open critical findings:** findings of severity critical with an available fix in the deployed images, nightly scan (`scan-images.yml`); left out when the scan is older than 48 hours | 0 | ISO/IEC 25010, security |

A rebuild for measuring uses Hetzner's *Rebuild*, which keeps the server; the server is never deleted for it, and each one needs the owner's yes, because every site is offline meanwhile. Afterwards its times are added to `rebuilds.toml`.

The other values above stay internal: they serve operation and alarms. An outage of more than 15 minutes still raises an alarm.
