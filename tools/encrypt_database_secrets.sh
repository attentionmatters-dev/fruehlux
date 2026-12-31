#!/usr/bin/env bash
# Encrypts the secrets of the platform database (ADR-0043) with SOPS and age,
# for the platform key named in .sops.yaml.
#
# Run by the workflow "Encrypt secrets" when the storage box is configured.
# Reads from the environment:
#   STORAGE_BOX_HOST      host name of the sub-account on the storage box
#   STORAGE_BOX_USER      its user name
#   STORAGE_BOX_PASSWORD  its password
# Writes under platform/database/ and lists both files in its kustomization:
#   storage-box.sops.yaml  the three values and the box's host key; every run
#   keys.sops.yaml         the password of Postgres and the password that
#                          encrypts the copies; written once and then kept,
#                          because a new value could not read the old copies
# The host key is read from the box and compared with the fingerprint that
# Hetzner publishes; a different key stops the run.
# Plain values only ever exist in a private temporary directory.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${STORAGE_BOX_HOST:?}" "${STORAGE_BOX_USER:?}" "${STORAGE_BOX_PASSWORD:?}"

# https://docs.hetzner.com/storage/storage-box/general (read 2026-12-31)
fingerprint="SHA256:XqONwb1S0zuj5A1CDxpOSuD2hnAArV1A3wKY7Z3sdgM"

dir=platform/database
plain="$(mktemp -d)"
trap 'rm -rf "$plain"' EXIT
chmod 700 "$plain"

encrypt() { # name
  sops --encrypt --filename-override "$dir/$1" --input-type yaml --output-type yaml \
    "$plain/$1" > "$dir/$1"
}

quoted() { # value -> a double-quoted YAML scalar
  VALUE="$1" python3 -c 'import json, os; print(json.dumps(os.environ["VALUE"]))'
}

ssh-keyscan -p 23 -t ed25519 "$STORAGE_BOX_HOST" 2>/dev/null > "$plain/known_hosts"
presented="$(ssh-keygen -l -E sha256 -f "$plain/known_hosts")"
if [[ "$presented" != *"$fingerprint"* ]]; then
  echo "::error::The storage box did not present the host key that Hetzner publishes."
  exit 1
fi

cat > "$plain/storage-box.sops.yaml" <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: storage-box
  namespace: database
type: Opaque
stringData:
  BOX_HOST: $(quoted "$STORAGE_BOX_HOST")
  BOX_USER: $(quoted "$STORAGE_BOX_USER")
  BOX_PASSWORD: $(quoted "$STORAGE_BOX_PASSWORD")
  KNOWN_HOSTS: $(quoted "$(cat "$plain/known_hosts")")
YAML
encrypt storage-box.sops.yaml

if [ ! -e "$dir/keys.sops.yaml" ]; then
  cat > "$plain/keys.sops.yaml" <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: database-keys
  namespace: database
type: Opaque
stringData:
  POSTGRES_PASSWORD: "$(openssl rand -hex 32)"
  COPY_PASSWORD: "$(openssl rand -hex 32)"
YAML
  encrypt keys.sops.yaml
fi

for file in storage-box.sops.yaml keys.sops.yaml; do
  grep -q -- "- $file" "$dir/kustomization.yaml" ||
    sed -i "/^  - network-policy.yaml$/a\\  - $file" "$dir/kustomization.yaml"
done

echo "Database secrets written for recipient $(sed -n 's/^ *age: //p' .sops.yaml)"
