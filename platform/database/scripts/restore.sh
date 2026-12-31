#!/bin/sh
# Run by the Postgres image once, while it sets up an empty data folder and
# before it accepts connections: loads the copy that fetch.sh brought. The copy
# holds all roles and databases; "role postgres already exists" is expected.
set -eu
if [ ! -s /restore/latest.sql.gz ]; then
  echo "no copy to restore"
  exit 0
fi
gunzip -c /restore/latest.sql.gz | psql --username postgres --dbname postgres --quiet --output /dev/null
echo "copy restored"
