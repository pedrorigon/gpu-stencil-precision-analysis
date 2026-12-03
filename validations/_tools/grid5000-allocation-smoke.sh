#!/usr/bin/env bash
# V03 · A100 acceptance on Grid'5000 Lille as a passive OAR deploy job (DEC-080).
# Usage: oarsub ... -t deploy -p "host IN ('NODE')" "bash STAGE/grid5000-allocation-smoke.sh NODE ATTEMPT [IMAGE]"
# NODE may be "auto" for a queued job: the single host of the OAR node file. Any Lille node can rehearse the A100 path.
# IMAGE is debian13-big by default. That image ships NVIDIA's open kernel modules, which need compute capability 7.5 or
# newer: on the V100 of chifflot-8 (7.0), attempt 2254076 stopped at "nvidia-ctk cdi generate" with "Driver Not
# Loaded". Pascal and Volta nodes take debiannvlegacy13-big, the same revision with the proprietary module.
# STAGE holds the worker paper1-reprohpc-<revision>.pyz, provision-debian13.sh, ssh-bin/ and field-ssh; the study
# checkout is at REVISION. The deployed node runs the worker with the pinned CPython of the target, not with its system
# python3: attempt 2253875 stopped at "The node interpreter differs from the pinned SHA-256". Attempt 2255132 lost its
# first trial to the container startup affinity race of ReproHPC 8a56cc7, fixed in 93c0877, so the worker is current.
# The experiment asks for one GPU, and an OAR deploy job owns the whole node: the worker sees only GPU 0, by UUID, so
# the container gets one device and calibration can address one GPU. A100 attempt 2255142 stopped before its first
# trial because the base CPU frequency of chuc's EPYC 7513 was unresolved; ReproHPC 1104e91 reads it. Outputs carry the
# ATTEMPT suffix, so earlier attempts stay intact.
set -euo pipefail
umask 077
node=${1:?node}
attempt=${2:?attempt}
image=${3:-debian13-big}
image_revision=2026111610
stage="$HOME/paper1-a100-20261127"
study="$HOME/gpu-stencil-precision-analysis"
revision=f96eec3c348146031adaeb3c7fd6ef037fd72bca
worker_sha=ab6bdbd681e8facac4379f8dea482766816ca0f852662ab4717590340ca0752a
archive="$HOME/gpu-stencil-images/cpython-3.12.16+20261124-x86_64-unknown-linux-gnu-install_only.tar.gz"
archive_sha=6774c7f49ee21c1723f7ac91961a5bf9f3ee3ae6e4d82ff58bd358958b546461
python_rel=python/bin/python3.12
python_sha=5d57be9687bd2c6612900d06ab99ec5f1237d866ddfea06bdcb856e4844ce638
export REPROHPC_REVISION=1104e91911dd105d5b7dabd9dfb39a950ad566bc
worker="$stage/paper1-reprohpc-${REPROHPC_REVISION:0:7}.pyz"

test -n "${OAR_JOB_ID:-}"
[[ $attempt =~ ^[a-z0-9-]+$ ]]
[[ $image = debian13-big || $image = debiannvlegacy13-big ]]
export OAR_FILE_NODES="${OAR_FILE_NODES:-${OAR_NODEFILE:?}}"
if [[ $node = auto ]]; then
    node=$(sort -u "$OAR_FILE_NODES")
    [[ $node =~ ^[a-z0-9-]+\.lille\.grid5000\.fr$ ]]
fi
test "$(sort -u "$OAR_FILE_NODES")" = "$node"
test "$(oarstat -s -j "$OAR_JOB_ID")" = "$OAR_JOB_ID: Running"
test "$(git -C "$study" rev-parse HEAD)" = "$revision"
test -z "$(git -C "$study" status --porcelain --untracked-files=no)"
printf '%s  %s\n' "$worker_sha" "$worker" | sha256sum --check --quiet
printf '%s  %s\n' "$archive_sha" "$archive" | sha256sum --check --quiet
printf '%s\n' "$OAR_JOB_ID" > "$stage/job-id-$attempt.txt"
printf '%s %s\n' "$image" "$image_revision" > "$stage/image-$attempt.txt"
oarstat -fj "$OAR_JOB_ID" > "$stage/allocation-$attempt.txt"
export FIELD_NODE_KEYS="$stage/${node%%.*}-${OAR_JOB_ID}.known_hosts"
export FIELD_ALLOCATED_NODE="$node"
export PATH="$stage/ssh-bin:$PATH"
cd "$study"

printf '%s\n' deploying > "$stage/phase-$attempt.txt"
python3 "$worker" experiment deploy validations/grid5000-smoke --target chuc --node "$node" \
    --deployment validations/_config/grid5000.json --revision "$revision" \
    --image "$image" --image-revision "$image_revision" --host "$node" --provision "$stage/provision-debian13.sh" \
    --apply --receipt "$stage/deployment-$attempt.json" > "$stage/deploy-output-$attempt.json" 2> "$stage/deploy-$attempt.stderr"
test -s "$stage/deployment-$attempt.json"
test -s "$FIELD_NODE_KEYS"

printf '%s\n' validating-solvers > "$stage/phase-$attempt.txt"
result=0
/usr/bin/ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no \
    -o "UserKnownHostsFile=$FIELD_NODE_KEYS" -o HostKeyAlgorithms=ssh-ed25519 -o ConnectTimeout=10 \
    "$node" bash -s -- "$OAR_JOB_ID" "$revision" "$stage" "$study" "$node" "$attempt" "$archive" "$archive_sha" \
    "$python_rel" "$python_sha" "$worker" <<'SMOKE' > "$stage/solver-$attempt.stdout" 2> "$stage/solver-$attempt.stderr" || result=$?
set -euo pipefail
umask 077
export OAR_JOB_ID=$1
revision=$2 stage=$3 study=$4 node=$5 attempt=$6 archive=$7 archive_sha=$8 python_rel=$9 python_sha=${10} worker=${11}
export REPROHPC_REVISION=1104e91911dd105d5b7dabd9dfb39a950ad566bc
test "$(hostname -f)" = "$node"
test "$(uname -m)" = x86_64
nvidia-smi --query-gpu=index,uuid,name,driver_version,memory.total --format=csv,noheader
gpu=$(nvidia-smi --query-gpu=index,uuid --format=csv,noheader | awk -F', ' '$1 == 0 {print $2}')
[[ $gpu =~ ^GPU-[0-9a-f-]+$ ]]
export CUDA_VISIBLE_DEVICES=$gpu
printf 'selected %s\n' "$gpu"
printf '%s  %s\n' "$archive_sha" "$archive" | sha256sum --check --quiet
interpreter=$(mktemp -d "${TMPDIR:-/tmp}/paper1-python.XXXXXXXX")
tar -xzf "$archive" -C "$interpreter"
worker_python="$interpreter/$python_rel"
printf '%s  %s\n' "$python_sha" "$worker_python" | sha256sum --check
cd "$study"
exec "$worker_python" "$worker" experiment run validations/grid5000-smoke --target chuc --node "$node" \
    --deployment validations/_config/grid5000.json --revision "$revision" --mode allocation \
    --allow-draft --allocation-receipt "$stage/deployment-$attempt.json" --state "$stage/solver-state-$attempt"
SMOKE
printf '%s\n' "$result" > "$stage/solver-$attempt.rc"
printf '%s\n' artifacts-ready > "$stage/phase-$attempt.txt"
exit "$result"
