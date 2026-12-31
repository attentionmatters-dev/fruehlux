#!/bin/sh
# Gives every application its user and its database (ADR-0042): one file per
# application under /roles, named like the application and holding its
# password. Existing users and databases are kept; the password is set again.
set -eu
PGPASSWORD="$(cat /keys/POSTGRES_PASSWORD)"
export PGPASSWORD
. /scripts/wait.sh
for file in /roles/*; do
  [ -e "$file" ] || continue
  role="$(basename "$file")"
  psql --host postgres --username postgres --dbname postgres --quiet \
    -v ON_ERROR_STOP=1 -v role="$role" -v password="$(cat "$file")" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', :'role')
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'role') \gexec
SELECT format('ALTER ROLE %I PASSWORD %L', :'role', :'password') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'role', :'role')
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'role') \gexec
SQL
  echo "role and database ready: $role"
done
