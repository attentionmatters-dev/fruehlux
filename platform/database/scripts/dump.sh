#!/bin/sh
# First step of the hourly copy: all roles and databases as one compressed file.
set -eu
PGPASSWORD="$(cat /keys/POSTGRES_PASSWORD)"
export PGPASSWORD
. /scripts/wait.sh
pg_dumpall --host postgres --username postgres --file /work/all.sql
# A complete dump ends with this line; the size says nothing, an empty database is small.
grep -q "PostgreSQL database cluster dump complete" /work/all.sql
gzip /work/all.sql
