#!/usr/bin/env bash
#SBATCH --job-name=stencil-discovery
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --time=00:05:00
#SBATCH --output=slurm-%x-%j.out
# Descoberta não invasiva de um nó de computação (somente leitura; nenhuma carga de GPU):
# ferramentas disponíveis (nvcc, cmake, python3, R), driver/GPU, inventário completo e a verificação prévia do
# experimento fatorial (experiments/runner/preflight.py; DEC-033), que diz o que falta neste nó para ele rodar.
# No nó alocado pelo usuário, via túnel SSH direto (nada roda no frontend):
#   ssh -J gppd-hpc <nó> 'cd <repositório> && bash environment/pcad_discovery.sbatch'
# ou em lote: sbatch -p grace environment/pcad_discovery.sbatch
set -uo pipefail
cd "${SLURM_SUBMIT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}" || exit 1
out="data/raw/discovery/$(hostname)_${SLURM_JOB_ID:-direct}"
mkdir -p "$out"
{
  for tool in nvcc cmake python3 Rscript nix gcc g++ nvidia-smi compute-sanitizer module; do
    printf '%-18s %s\n' "$tool" "$(command -v "$tool" || echo ausente)"
  done
  ls -d /usr/local/cuda* /opt/nvidia* 2>/dev/null
  nvcc --version 2>&1 | tail -2
  cmake --version 2>&1 | head -1
  python3 -c 'import sys; print("python", sys.version.split()[0])' 2>&1
} >"$out/tools.txt" 2>&1
environment/collect_env.sh "$out"
python3 experiments/runner/preflight.py --report "$out/preflight.txt" || echo "verificação prévia com bloqueios: ver $out/preflight.txt"
echo "inventário em $out"
