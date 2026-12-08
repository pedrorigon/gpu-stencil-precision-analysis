#!/usr/bin/env bash
# One ReproHPC session of a registered experiment as a step of an existing Slurm allocation (Etapa 3, DEC-102).
# Usage: existing-allocation-session.sh STAGE REVISION BUNDLE_SHA256 WORKER_REVISION WORKER_SHA256 EXPERIMENT PROFILE
#        BUDGET_S TAG [--rehearsal]
# --rehearsal checks the pipeline of a registered experiment and publishes to STAGE/rehearsal-raw only.
# STAGE holds study-REVISION.bundle and reprohpc-WORKER_REVISION.pyz. The first session of a node clones the revision
# into node-local scratch, compiles the experiment once (STAGE/TAG/compiled.json) and starts the execution; later
# sessions reuse the checkout and the compiled file and resume the same state directory (STAGE/TAG/controller), so the
# execution continues block by block, also in a later allocation on the same node.
set -euo pipefail
umask 077
test "$#" -eq 9 || test "$#" -eq 10 -a "${10:-}" = --rehearsal
stage=$1 revision=$2 bundle_sha=$3 worker_revision=$4 worker_sha=$5 experiment=$6 profile=$7 budget=$8 tag=$9
rehearsal=()
if [[ ${10:-} = --rehearsal ]]; then rehearsal=(--rehearsal); fi
test -n "${SLURM_JOB_ID:-}" && test -n "${SLURM_STEP_ID:-}"
export REPROHPC_REVISION="$worker_revision" GIT_LFS_SKIP_SMUDGE=1
bundle="$stage/study-$revision.bundle"
worker="$stage/reprohpc-$worker_revision.pyz"
test "$(sha256sum "$bundle" | cut -d' ' -f1)" = "$bundle_sha"
test "$(sha256sum "$worker" | cut -d' ' -f1)" = "$worker_sha"
home="$stage/$tag"
mkdir -p "$home"
log="$home/session-$SLURM_JOB_ID-$SLURM_STEP_ID"
dir="/scratch/$USER/$tag"
if [[ ! -d $dir/source/.git ]]; then
    rm -rf "$dir"
    mkdir -p "$dir"
    git clone --quiet --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$dir/source"
    git -C "$dir/source" fetch --quiet -- "$bundle" HEAD
    git -C "$dir/source" switch --quiet --detach "$revision"
fi
cd "$dir/source"
if [[ $(git rev-parse HEAD) != "$revision" ]]; then  # revisão nova (emenda): busca no bundle e troca o checkout
    git fetch --quiet -- "$bundle" HEAD
    git switch --quiet --detach "$revision"
fi
test "$(git rev-parse HEAD)" = "$revision"
test -z "$(git status --porcelain)"
read -r archive archive_sha python_rel python_sha < <(python3 - "$profile" <<'PY'
import json
from pathlib import Path
import sys
runtime = json.loads(Path(sys.argv[1]).read_text())["targets"]["tupi"]["runtime"]
target = json.loads(Path("experiments/_config/targets/stencil-x86_64.json").read_text())["runtime"]
print(runtime["worker_python_archive"], target["worker_python_archive_sha256"], target["worker_python"], target["worker_python_sha256"])
PY
)
archive=${archive/#\~/$HOME}
worker_python="$dir/$python_rel"
if [[ ! -x $worker_python ]]; then
    printf '%s  %s\n' "$archive_sha" "$archive" | sha256sum --check > "$home/interpreter-archive.sha256"
    tar -xzf "$archive" -C "$dir"
fi
printf '%s  %s\n' "$python_sha" "$worker_python" | sha256sum --check > "$home/interpreter.sha256"
compiled="$home/compiled.json"
if [[ ! -f $compiled ]]; then
    python3 - "$PWD" "$profile" "${#rehearsal[@]}" "$stage/rehearsal-raw" > "$home/deployment.json" <<'PY'
import json
from pathlib import Path
import sys
settings = json.loads(Path(sys.argv[2]).read_text())
settings["targets"]["tupi"]["runtime"]["source"] = sys.argv[1]
if sys.argv[3] == "1":
    settings["targets"]["tupi"]["publication"]["results_dir"] = sys.argv[4]
print(json.dumps(settings))
PY
    "$worker_python" experiments/_tools/compile_existing_allocation.py "$worker" "$experiment" "$home/deployment.json" \
        "$revision" "$budget" "${rehearsal[@]}" > "$compiled.tmp"
    mv "$compiled.tmp" "$compiled"
fi
resume=()
if [[ -f $home/controller/ledger.json ]]; then resume=(--resume); fi
printf '%s %s %s\n' "$(date -u +%FT%TZ)" "$SLURM_JOB_ID.$SLURM_STEP_ID" "${resume[*]:-start}" >> "$home/sessions.log"
"$worker_python" "$worker" run "$compiled" --mode allocation --state "$home/controller" "${resume[@]}" \
    > "$log.stdout" 2> "$log.stderr"
