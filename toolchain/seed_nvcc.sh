#!/usr/bin/env bash
set -euo pipefail

compiler=$1
shift
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)

for argument in "$@"; do
  if [[ "$argument" == *.cu && -f "$argument" ]]; then
    source=$(realpath -- "$argument")
    digest=$(printf '%s' "${source#"$root"/}" | sha256sum)
    exec "$compiler" "--frandom-seed=${digest%% *}" "$@"
  fi
done

exec "$compiler" "$@"
