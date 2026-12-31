# shellcheck shell=sh
# Sourced by dump.sh and roles.sh: waits until Postgres answers over the network.
# A pod that has just started can be refused for some seconds, until the cluster
# has applied the network policies to it; the line printed shows how long it took.
tries=0
until pg_isready --host postgres --username postgres --quiet; do
  tries=$((tries + 1))
  if [ "$tries" -ge 30 ]; then
    echo "postgres not reachable after 60 seconds"
    exit 1
  fi
  sleep 2
done
echo "postgres reachable after $((tries * 2)) seconds"
