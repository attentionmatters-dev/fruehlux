#!/bin/sh
# Init container of Postgres (ADR-0043): when the data folder is empty, fetch
# the latest copy from the storage box, so that restore.sh loads it before
# Postgres accepts connections. A storage box that cannot be read stops the
# start: an empty database must never replace one that has a copy.
set -eu
if [ -e "$PGDATA/PG_VERSION" ]; then
  echo "database exists, nothing to fetch"
  exit 0
fi
. /scripts/remote.sh
rclone mkdir copy:
latest="$(rclone lsf copy: --files-only --include 'all-*.sql.gz' | sort | tail -n 1)"
if [ -z "$latest" ]; then
  echo "no copy on the storage box, starting empty"
  exit 0
fi
rclone copyto "copy:$latest" /restore/latest.sql.gz
echo "fetched $latest"
