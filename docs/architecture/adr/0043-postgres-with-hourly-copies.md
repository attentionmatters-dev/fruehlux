---
title: "ADR-0043: Postgres with hourly copies"
date: 2026-12-31
status: Accepted
---

# ADR-0043 – Postgres with hourly copies

**Status:** Accepted (merged by the owner on 2026-12-31)  
**Date:** 2026-12-31  
**Author:** attentionmatters-dev

---

## 1. Context

[ADR-0042](0042-postgres-as-a-platform-service.md) chose Postgres on the platform with a continuous backup to object storage at Hetzner. Its price was not verified then. Verified on 2026-12-31, object storage costs a base price of 6.49 euros a month (net) as soon as one bucket exists, however little it holds.

The first application that needs the database has one user, the owner. The owner already rents a storage box at Hetzner for the backup of the NAS; it has room, speaks SFTP and takes snapshots of its own, but it is no object storage and cannot take a continuous backup.

The owner's operating principles are unchanged: the system reports its own failures, restoring is preferred over avoiding every outage, and what has not been rehearsed does not count as solved.

---

## 2. Options Considered

### Option A – Hourly copies to the storage box
Postgres runs as one instance in the cluster. Every hour a job writes a full copy of each database, encrypted, to the storage box. No additional cost. At most one hour of data is lost when the server is lost.

### Option B – Continuous backup to object storage (ADR-0042)
At most 15 minutes of data lost. 6.49 euros a month, an operator and a backup component in the cluster.

### Option C – A daily copy to the NAS only
No additional cost and no new account. Up to one day of data lost, and restoring depends on the owner's home connection.

---

## 3. Decision

**Chosen option:** A – hourly copies to the storage box (owner's choice of 2026-12-31). It replaces the backup and the operator of ADR-0042; the rest of ADR-0042 stays: Postgres on the platform, one database and one user per application, the split between platform and application.

- **Postgres without an operator:** one instance as a stateful set on the server's disk, with fixed requests and limits. An operator earns its memory with replicas and continuous backup; neither is used here.
- **Hourly copy:** a job in the cluster dumps every database, encrypts the dump with the platform's key and writes it to the storage box over SFTP, under a sub-account that can reach its own folder only. The box keeps its own snapshots.
- **Second place:** once a day the NAS fetches the encrypted copies from the storage box, within its hours for scheduled jobs. This covers the loss of the storage box or of the Hetzner account.
- **Restore:** after a rebuild of the server an empty database restores the latest copy by itself, before applications start. The restore is rehearsed once before the service counts as built, and again with every rehearsal of the rebuild.
- **Noticing:** the job reports the time of its last successful copy; an alert fires when the latest copy is older than two hours.
- **Target figures, checked in the rehearsal:** at most 60 minutes of data lost when the server is lost; the database is back within the 60 minutes the platform allows for a rebuild (ADR-0029).
- **Before the first invited user of any application,** this decision is reviewed: continuous backup (option B) can replace the hourly copy without a change to the applications.

### Hourly copies in four questions (ADR-0013)

1. **Problem and place:** the database must survive the loss of the server; the copies lie outside the cluster, in two places.
2. **Why over the alternative:** continuous backup costs every month and adds two components, for a gain of 45 minutes that one user does not need.
3. **Strengths and weaknesses:** no cost, few parts, a copy is a plain file that any Postgres can read. Up to an hour of decisions can be lost, and a full copy every hour only suits small databases.
4. **What goes wrong and how it is noticed:** the job fails or the box is full (alert on the age of the latest copy), or a copy cannot be restored (found in the rehearsal, not in the emergency).

---

## 4. Consequences

**Positive:**
- No new running cost and no operator in the cluster.
- A restore needs one file and no special tool.

**Negative / Trade-offs:**
- Up to 60 minutes of data lost instead of 15.
- The platform is no longer stateless: a rebuild now includes a restore, and the workflow that destroys the cluster needs a check that a current copy exists.
- Personal data of users lies on the storage box and on the NAS, encrypted; the data protection texts of an application name both places before it invites anyone.
- The owner creates the sub-account on the storage box once.

**Risks:**
- Loss of data between the last copy and a failure, within the target above.
- Stored personal data raises the bar for access to the cluster and to the copies; the threat model is updated when the service is built.

---

## 5. References

- [ADR-0042](0042-postgres-as-a-platform-service.md), [ADR-0029](0029-release-candidate-1-criteria.md)
- [Platform contract](../../platform-contract.md)
