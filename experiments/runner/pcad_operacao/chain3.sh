#!/bin/bash
# Fila da opção B (DEC-030): C2 válida, histogramas, C1 válida (réplica 1 e 2), C2 réplica 2, C1 réplica 3.
source ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.env
IMG=gpu-stencil-env:nixpkgs-6f06d20
PLAT=data/raw/session_tupi5_20261108T184711Z/platform.json
B=build/x86_64-sm89-nix-oci
run() { podman run --rm --device nvidia.com/gpu=all --hostname "${PCAD_NODE:?defina PCAD_NODE}" -v "$PWD:/work" -w /work -e SLURM_JOB_ID=${SLURM_JOB_ID:?} -e SLURM_JOB_PARTITION=tupi -e SLURM_JOB_NODELIST=tupi5 "$IMG" "$@"; }
step() {  # rótulo pasta id desenho [opções]
  local label=$1 dir=$2 id=$3 design=$4; shift 4
  echo "== $label $(date +%T)"
  echo "$dir/data/raw/$id/runs.csv" > ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/chain3.current
  cd "$dir" || return 1
  run python3 experiments/runner/run_campaign.py --design "$design" --platform "$PLAT" --build-dir "$B" --campaign-id "$id" "$@"
  echo "-- $label terminou com código $? às $(date +%T)"
}
step "C2 replicação 1 válida" "$C2D" "$C2ID" "data/raw/continuation/$C2ID.csv" --select replicate=1 --resume
step "histogramas" "$C2D" "$HID" experiments/design/precision_histogram_c248.csv
step "C1 replicação 1 válida" "$C1D" "$C1ID" "data/raw/continuation/$C1ID.csv" --select replicate=1 --resume
step "C1 replicação 2 válida" "$C1D" "$C1ID" "data/raw/continuation/$C1ID.csv" --select replicate=2 --resume
step "C2 replicação 2 válida" "$C2D" "$C2ID" "data/raw/continuation/$C2ID.csv" --select replicate=2 --resume
step "C1 replicação 3 válida" "$C1D" "$C1ID" "data/raw/continuation/$C1ID.csv" --select replicate=3 --resume
echo "== FILA_FIM $(date +%T)"
