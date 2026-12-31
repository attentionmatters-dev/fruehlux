# shellcheck shell=bash
# Shared by the scripts that encrypt secrets for the cluster with SOPS and age
# (ADR-0017), for the platform key named in .sops.yaml. Source it from the
# repository root. Plain values only ever exist in the private temporary
# directory $plain, which is removed when the script ends.

plain="$(mktemp -d)"
trap 'rm -rf "$plain"' EXIT
chmod 700 "$plain"

encrypt() { # folder name: encrypts $plain/<name> to <folder>/<name>
  sops --encrypt --filename-override "$1/$2" --input-type yaml --output-type yaml \
    "$plain/$2" > "$1/$2"
}

quoted() { # value -> a double-quoted YAML scalar
  VALUE="$1" python3 -c 'import json, os; print(json.dumps(os.environ["VALUE"]))'
}

list() { # folder name: lists the file in the folder's kustomization, once
  grep -q -- "- $2" "$1/kustomization.yaml" ||
    sed -i "/^  - network-policy.yaml$/a\\  - $2" "$1/kustomization.yaml"
}

stamp() { # file: renews the annotation that restarts the pods with new secrets
  local now
  now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  sed -i "s|^\( *fruehlux/secrets-updated: \).*|\1\"$now\"|" "$1"
  grep -q "secrets-updated: \"$now\"" "$1" || {
    echo "::error::$1 has no annotation fruehlux/secrets-updated"
    exit 1
  }
}
