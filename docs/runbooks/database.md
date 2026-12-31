# Runbook: platform database

Postgres for the applications, with an hourly copy outside the cluster ([ADR-0042](../architecture/adr/0042-postgres-as-a-platform-service.md), [ADR-0043](../architecture/adr/0043-postgres-with-hourly-copies.md)). The manifests are in `platform/database/`. The cluster changes only through Git; no step below edits it by hand.

**State:** delivered since 2026-12-31 (`clusters/fruehlux/database.yaml`); no application stores data yet. The restore in the cluster is rehearsed before the first one does.

## One-time setup

1. **Owner:** create a sub-account on the storage box with a folder of its own and SSH access, and store its host name, user name and password as the secrets `STORAGE_BOX_HOST`, `STORAGE_BOX_USER` and `STORAGE_BOX_PASSWORD` of the environment `production`.
2. Run *Actions → Encrypt secrets*. It compares the host key of the box with the fingerprint Hetzner publishes, writes `storage-box.sops.yaml` and, once only, `keys.sops.yaml`, and opens a pull request.
3. Deliver: a pull request adds `clusters/fruehlux/database.yaml`.
4. Rehearse the restore (below) before an application stores data.

## How it works

- **Copy:** the cron job `copy` runs every hour: `pg_dumpall` writes all roles and databases into one file, rclone encrypts it and writes it to the folder `copies` on the storage box, as `all-<time>.sql.gz.bin`. Copies older than 14 days are removed; the box keeps snapshots of its own.
- **Restore:** when Postgres starts with an empty data folder, its init container fetches the latest copy, and Postgres loads it before it accepts connections. With no copy on the box it starts empty. If the box cannot be read, it does not start.
- **Keys:** `keys.sops.yaml` holds the password of Postgres and the password that encrypts the copies. It is written once and never replaced: a new password could not read the old copies. It can be read with the platform key only ([GitOps runbook](gitops.md)).
- **Applications:** the job `roles` gives every application a user and a database of its own, from one secret per application (`role-<application>`). *Encrypt secrets* writes that secret together with the address the application uses, once, and the job runs again whenever a new one is added. An application also needs a rule in `network-policy.yaml` to reach Postgres.

## Rehearsing the restore

Every night the job `rehearsal` fetches the latest copy from the storage box, loads it into a Postgres that exists only for this run and prints what arrived (`restore rehearsed: N databases, M roles`). The running database is not touched. The alert *Database restore not rehearsed* fires when no run has succeeded for two days. This shows that a copy can be fetched, decrypted and loaded; it does not show that Postgres starts from it after a loss of the server.

Part of every rehearsal of the rebuild ([cluster runbook](cluster.md)): after *Rebuild server* the data of the applications must be back without a manual step. Check in the application that an entry made before the rebuild, and before the last full hour, is there. Record the result in the pull request or issue of the rehearsal.

## Typical failures

- **The latest copy is too old:** the job failed. Its log names the step: `dump` (Postgres not reachable) or `send` (storage box not reachable, full, or password changed). After a changed password of the sub-account: update the secret and run *Encrypt secrets*.
- **Postgres does not start after a rebuild:** the init container `fetch` could not read the storage box. Fix the access; do not remove the init container, or an empty database replaces the data.
- **`knownhosts: key mismatch` in the log of `fetch` or `send`:** rclone asked the box for another kind of host key than the recorded Ed25519 one. `scripts/remote.sh` names the kind; it must match the kind `tools/encrypt_database_secrets.sh` reads.
- **`Connection refused` in the log of `dump` or `roles`:** a pod that has just started can be refused for some seconds until the network policies apply to it; the jobs wait up to a minute and print how long it took. `postgres not reachable after 60 seconds` means Postgres is down or a policy does not match.
- **A correction does not reach a failing pod:** should not happen, the stateful set replaces pods in parallel. If it does, `kubectl -n database delete pod postgres-0` starts the pod with the delivered version; the data stay on the volume.
- **The storage box presents another host key:** *Encrypt secrets* stops. Compare with Hetzner's documentation before changing the fingerprint in `tools/encrypt_database_secrets.sh`.
- **A copy must be read by hand:** `rclone` with a `crypt` remote over the folder `copies`, file name encryption off, and the password `COPY_PASSWORD`; the result is a gzip file of plain SQL.
