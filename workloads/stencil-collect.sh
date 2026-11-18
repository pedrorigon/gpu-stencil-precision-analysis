#!/usr/bin/env bash
set -euo pipefail

trial="${REPROHPC_TRIAL_DIR:?}/stencil"
for artifact in runs.csv campaign.json MANIFEST.sha256; do
    test -s "$trial/$artifact"
done
