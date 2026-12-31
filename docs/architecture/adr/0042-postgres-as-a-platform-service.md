---
title: "ADR-0042: Postgres as a platform service"
date: 2026-12-30
status: Superseded in part by ADR-0043
---

# ADR-0042 – Postgres as a platform service

**Status:** Accepted (merged by the owner on 2026-12-30); backup and operator superseded by [ADR-0043](0043-postgres-with-hourly-copies.md)  
**Date:** 2026-12-30  
**Author:** attentionmatters-dev

---

## 1. Context

The platform holds no state today; the contract asks for an owner decision before a database, a volume or a backup is added. Klarflux as a hosted app (spec *Hosted app, version 1* in attentionmatters-dev/klarflux) stores postings, decisions and the experience entries of its users, which is personal data.

The server is rebuilt from code within minutes and may be lost at any time. The owner's operating principles apply: the system reports its own failures, restoring is preferred over avoiding every outage, and what has not been rehearsed does not count as solved.

---

## 2. Options Considered

### Option A – Postgres on the platform
Postgres runs in the cluster under an operator (CloudNativePG), with continuous backup to object storage at Hetzner and a rehearsed restore. Hardly any additional cost; operation and backup are ours.

### Option B – A rented database in the EU
A provider operates and backs up the database. Less operation, but a monthly fee (estimated 15 to 25 euros, not verified), a further contract and processor, and data outside the platform.

### Option C – A database file inside the application
SQLite in the application's volume, copied to object storage. The simplest, but no platform service, and the application can run as one instance only.

---

## 3. Decision

**Chosen option:** A – Postgres on the platform (owner's choice of 2026-12-30).

- **Platform:** provides Postgres, one database and one user per application, continuous backup (base backups and write-ahead log) to a bucket at Hetzner, an alert when the backup is late, and a restore that is rehearsed: after a rebuild of the server the database comes back from the bucket without manual steps.
- **Two places (owner's choice of 2026-12-30):** the continuous backup goes to the bucket at Hetzner; once a day an encrypted copy goes to the owner's NAS over the tailnet, within its hours for scheduled jobs. The restore uses the bucket; the copy on the NAS covers the loss of the bucket or of the Hetzner account and is part of the rehearsal once. When the NAS services move to Hetzner, the second place is decided anew.
- **Application:** owns its data model and migrations, keeps each user's data separate, and names the database as a requirement. It never reaches another application's database.
- **Target figures, checked in the rehearsal:** at most 15 minutes of data lost when the server is lost; the database is back within the 60 minutes the platform allows for a rebuild (ADR-0029).
- **Until the first rehearsal has passed,** the service is marked as planned and holds no data of invited users.
- **Memory:** operator and database are given fixed requests and limits and measured after rollout; if the 4 GB server does not carry them next to the existing workloads, a larger server type is proposed with its cost before anything else is cut.

### Postgres under an operator in four questions (ADR-0013)

1. **Problem and place:** applications need durable, structured data; the service sits next to the applications in the cluster, its backup outside it.
2. **Why over the alternative:** a rented database costs every month and moves personal data to a further processor; a file per application is no shared service.
3. **Strengths and weaknesses:** standard database, backup and restore are declared in Git. One more operator and the first stateful workload on a single server: an outage of the server is an outage of the database.
4. **What goes wrong and how it is noticed:** the backup stops (alert on its age), the disk fills (alert on free space), or a restore fails (found in the rehearsal, not in the emergency).

---

## 4. Consequences

**Positive:**
- A database for every later application without a new decision.
- Recovery is part of the rebuild that is already rehearsed.

**Negative / Trade-offs:**
- The platform is no longer stateless: a rebuild now includes a restore, and the workflow that destroys the cluster needs a check that a current backup exists.
- More memory and one more component to update.
- Object storage adds a small monthly cost (price not verified yet; stated before the build).
- The second copy adds a job on the NAS and stores personal data of users at the owner's home; the data protection texts of an application name both places before it invites anyone.

**Risks:**
- Loss of data between the last backup and a failure, within the target above.
- Stored personal data raises the bar for access to the cluster and to the bucket; the threat model is updated when the service is built.

---

## 5. References

- [ADR-0029](0029-release-candidate-1-criteria.md), [ADR-0003](0003-terraform-remote-state-management.md)
- [Platform contract](../../platform-contract.md)
