#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="${REPROHPC_SOURCE_DIR:?}/applications/integration${PYTHONPATH:+:$PYTHONPATH}"
exec python3 "${REPROHPC_WORKSPACE:?}/dispatch.py" "$@"
