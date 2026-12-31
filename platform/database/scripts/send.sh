#!/bin/sh
# Second step of the hourly copy: writes the file encrypted to the storage box
# and removes copies older than 14 days. The box keeps snapshots of its own.
set -eu
. /scripts/remote.sh
name="all-$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
rclone copyto /work/all.sql.gz "copy:$name"
rclone delete copy: --include 'all-*.sql.gz' --min-age 14d
echo "copy written: $name"
