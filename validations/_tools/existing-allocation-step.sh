#!/usr/bin/env bash
# Run one registered validation as a step of an existing Slurm allocation (DEC-080).
# Usage: existing-allocation-step.sh STAGE REVISION BUNDLE_SHA256 WORKER_REVISION WORKER_SHA256 VALIDATION PROFILE BUDGET_S TAG [--publication-caps]
# STAGE holds study-REVISION.bundle and reprohpc-WORKER_REVISION.pyz; the result goes to STAGE/TAG-allocation-STEP.
set -euo pipefail
umask 077
test "$#" -ge 9
stage=$1 revision=$2 bundle_sha=$3 worker_revision=$4 worker_sha=$5 validation=$6 profile=$7 budget=$8 tag=$9
caps=()
if test "${10:-}" = --publication-caps; then caps=(--publication-caps); fi
test -n "${SLURM_JOB_ID:-}" && test -n "${SLURM_STEP_ID:-}"
export REPROHPC_REVISION="$worker_revision" GIT_LFS_SKIP_SMUDGE=1
bundle="$stage/study-$revision.bundle"
worker="$stage/reprohpc-$worker_revision.pyz"
test "$(sha256sum "$bundle" | cut -d' ' -f1)" = "$bundle_sha"
test "$(sha256sum "$worker" | cut -d' ' -f1)" = "$worker_sha"
result="$stage/$tag-allocation-$SLURM_STEP_ID"
mkdir "$result"
dir=$(mktemp -d "/scratch/$USER/$tag.XXXXXXXX")
printf '%s\n' "$dir" > "$result/work.txt"
git clone --quiet --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$dir/source"
git -C "$dir/source" fetch --quiet -- "$bundle" HEAD
git -C "$dir/source" switch --quiet --detach "$revision"
cd "$dir/source"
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
printf '%s  %s\n' "$archive_sha" "$archive" | sha256sum --check > "$result/interpreter-archive.sha256"
tar -xzf "$archive" -C "$dir"
worker_python="$dir/$python_rel"
printf '%s  %s\n' "$python_sha" "$worker_python" | sha256sum --check > "$result/interpreter.sha256"
python3 - "$PWD" "$profile" > "$result/deployment.json" <<'PY'
import json
from pathlib import Path
import sys
settings = json.loads(Path(sys.argv[2]).read_text())
settings["targets"]["tupi"]["runtime"]["source"] = sys.argv[1]
print(json.dumps(settings))
PY
"$worker_python" validations/_tools/compile_existing_allocation.py "$worker" "$validation" "$result/deployment.json" \
    "$revision" "$budget" "${caps[@]}" > "$result/compiled.json"
"$worker_python" "$worker" run "$result/compiled.json" --mode allocation --state "$result/controller" \
    > "$result/run.stdout" 2> "$result/run.stderr"
