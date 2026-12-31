#!/bin/sh
# First step of the hourly copy: all roles and databases as one compressed file.
set -eu
PGPASSWORD="$(cat /keys/POSTGRES_PASSWORD)"
export PGPASSWORD
pg_dumpall --host postgres --username postgres --file /work/all.sql
gzip /work/all.sql
test "$(wc -c < /work/all.sql.gz)" -gt 1000
