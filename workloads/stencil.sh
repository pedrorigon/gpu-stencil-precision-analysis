#!/usr/bin/env bash
set -euo pipefail
exec python3 "${REPROHPC_WORKSPACE:?}/stencil_dispatch.py" "$@"
