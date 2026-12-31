#!/bin/sh
# The restore rehearsal (ADR-0043): loads the latest copy into a Postgres that
# exists only for this run and counts what arrived. The running database is
# not touched. "role postgres already exists" is expected, as in restore.sh.
set -eu
work="${WORK:-/work}"
copy="${COPY:-/restore/latest.sql.gz}"
if [ ! -s "$copy" ]; then
  echo "no copy to rehearse with"
  exit 1
fi
gunzip -c "$copy" | grep -q "PostgreSQL database cluster dump complete"
export PGDATA="$work/pgdata"
initdb --username postgres --auth trust --no-sync > /dev/null
pg_ctl start --wait --silent --log "$work/log" \
  -o "-c listen_addresses='' -c unix_socket_directories=$work -c shared_buffers=32MB"
gunzip -c "$copy" | psql --host "$work" --username postgres --dbname postgres --quiet --output /dev/null 2> "$work/errors" || true
count() {
  psql --host "$work" --username postgres --dbname postgres --tuples-only --no-align --command "$1"
}
databases="$(count "SELECT count(*) FROM pg_database WHERE NOT datistemplate")"
roles="$(count "SELECT count(*) FROM pg_roles WHERE rolcanlogin")"
errors="$(grep -c "ERROR" "$work/errors" || true)"
pg_ctl stop --mode fast --silent
# The copy recreates the role postgres, which exists: one error is expected.
if [ "$errors" -gt 1 ]; then
  echo "restore failed: $errors errors"
  exit 1
fi
echo "restore rehearsed: $databases databases, $roles roles"
