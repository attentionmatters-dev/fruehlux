#!/usr/bin/env bash
# Encrypts the secret of the platform's sign-in (ADR-0041) with SOPS and age,
# for the platform key named in .sops.yaml.
#
# Run by the workflow "Encrypt secrets" when the Google client is configured.
# Reads from the environment:
#   GOOGLE_CLIENT_ID      ID of the OAuth client in the Google Cloud console
#   GOOGLE_CLIENT_SECRET  its secret
# Writes platform/sign-in/secret.sops.yaml, lists it in the kustomization and
# renews the annotation that restarts the sign-in. The cookie secret is new
# with every run: everyone signs in again afterwards.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${GOOGLE_CLIENT_ID:?}" "${GOOGLE_CLIENT_SECRET:?}"

dir=platform/sign-in
# shellcheck source=tools/sops_lib.sh
. tools/sops_lib.sh

cat > "$plain/secret.sops.yaml" <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: oauth2-proxy
  namespace: sign-in
type: Opaque
stringData:
  client-id: $(quoted "$GOOGLE_CLIENT_ID")
  client-secret: $(quoted "$GOOGLE_CLIENT_SECRET")
  cookie-secret: "$(openssl rand -hex 16)"
YAML
encrypt "$dir" secret.sops.yaml
list "$dir" secret.sops.yaml
stamp "$dir/oauth2-proxy.yaml"

echo "Sign-in secret written for recipient $(sed -n 's/^ *age: //p' .sops.yaml)"
