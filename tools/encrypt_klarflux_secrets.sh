#!/usr/bin/env bash
# Encrypts the secrets of the klarflux application (klarflux ADR-0038,
# ADR-0039) with SOPS and age, for the platform key named in .sops.yaml.
#
# Run by the workflow "Encrypt secrets" when klarflux is configured.
# Reads from the environment:
#   KLARFLUX_INVITED            e-mail addresses that may use the application,
#                               separated by commas
#   KLARFLUX_ANTHROPIC_API_KEY  optional: the model key; without it the
#                               application runs without its AI steps
# Writes:
#   apps/klarflux/secret.sops.yaml             the values above; every run
#   apps/klarflux/database.sops.yaml           the address of its database, and
#   platform/database/role-klarflux.sops.yaml  the same password for Postgres;
#                                              both written once and then kept
# and renews the annotations that restart the application and, with a new
# password, run the job that creates its user and database.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${KLARFLUX_INVITED:?}"

app=apps/klarflux
database=platform/database
# shellcheck source=tools/sops_lib.sh
. tools/sops_lib.sh

{
  cat <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: klarflux
  namespace: klarflux
type: Opaque
stringData:
  KLARFLUX_INVITED: $(quoted "$KLARFLUX_INVITED")
YAML
  if [ -n "${KLARFLUX_ANTHROPIC_API_KEY:-}" ]; then
    echo "  KLARFLUX_ANTHROPIC_API_KEY: $(quoted "$KLARFLUX_ANTHROPIC_API_KEY")"
  fi
} > "$plain/secret.sops.yaml"
encrypt "$app" secret.sops.yaml
list "$app" secret.sops.yaml

if [ ! -e "$app/database.sops.yaml" ] || [ ! -e "$database/role-klarflux.sops.yaml" ]; then
  password="$(openssl rand -hex 32)"
  cat > "$plain/database.sops.yaml" <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: klarflux-database
  namespace: klarflux
type: Opaque
stringData:
  KLARFLUX_DATABASE_URL: "postgresql+psycopg://klarflux:$password@postgres.database:5432/klarflux"
YAML
  cat > "$plain/role-klarflux.sops.yaml" <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: role-klarflux
  namespace: database
type: Opaque
stringData:
  klarflux: "$password"
YAML
  encrypt "$app" database.sops.yaml
  encrypt "$database" role-klarflux.sops.yaml
  # A new password: the job that creates the user and the database runs again.
  stamp "$database/roles.yaml"
fi
list "$app" database.sops.yaml
list "$database" role-klarflux.sops.yaml
stamp "$app/deployment.yaml"

echo "klarflux secrets written for recipient $(sed -n 's/^ *age: //p' .sops.yaml)"
