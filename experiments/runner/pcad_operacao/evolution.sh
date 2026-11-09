#!/bin/bash
# Evolução temporal do erro do HotSpot3D, numa pausa registrada entre duas linhas dos histogramas.
LOG=${PCAD_SCRATCH:?defina PCAD_SCRATCH}/operator_pauses.log
cd ${PCAD_SCRATCH:?defina PCAD_SCRATCH}/stencil-c2
IMG=gpu-stencil-env:nixpkgs-6f06d20
R=$(pgrep -f '^python3 experiments/runner/run_campaign.py --design experiments/design/precision_histogram' | head -1)
[ -n "$R" ] || { echo "executor dos histogramas não encontrado"; exit 1; }
ok=0
for i in $(seq 1 600); do
  kill -STOP "$R"; sleep 0.02
  if ! pgrep -f '/hotspot3d( |$)|/fletcher_CUDA|stencil_compare' >/dev/null && [ -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null)" ]; then ok=1; break; fi
  kill -CONT "$R"; sleep 0.1
done
[ "$ok" = 1 ] || { echo "não consegui pausar"; exit 1; }
trap 'kill -CONT "$R"; echo "$(date -u +%FT%TZ) CONT $R (evolução do erro)" >> "$LOG"; echo "executor retomado às $(date +%T)"' EXIT
echo "$(date -u +%FT%TZ) STOP $R (evolução do erro do HotSpot3D)" >> "$LOG"
date +%T
podman run --rm --device nvidia.com/gpu=all --hostname "${PCAD_NODE:?defina PCAD_NODE}" -v "$PWD:/work" -w /work -e SLURM_JOB_ID=${SLURM_JOB_ID:?} "$IMG" python3 experiments/runner/accuracy_evolution.py --build-dir build/x86_64-sm89-nix-oci --workload-id hs3d-512x512x8-s20000 --precisions fp32,fp16s,bf16s,fp16,fp16a32,bf16,bf16a32,fp8e4m3s,fp8e5m2s,oz64,fp16d,fp16dsr,fp8e4m3dsr,q16dsr,q8dsr --checkpoint-every 1000 2>&1 | grep -v 'Sourcing\|ambiente Nix\|aviso' | tail -18 | cut -c1-120
date +%T
