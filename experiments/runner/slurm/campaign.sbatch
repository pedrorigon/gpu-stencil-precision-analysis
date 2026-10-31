#!/usr/bin/env bash
#SBATCH --job-name=stencil-campaign
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --time=01:00:00
#SBATCH --output=slurm-%x-%j.out
# Campanha em nó de computação do PCAD (partições grace = L40S/aarch64, tupi = RTX 4090/x86_64; o nó de
# login bloqueia gcc/nvcc). Política do PCAD: nada roda no frontend. Duas formas de uso:
#   (a) preferida — o usuário aloca o nó e a execução é feita por túnel SSH direto ao nó:
#         ssh -J gppd-hpc <nó> 'cd <repositório> && bash experiments/runner/slurm/campaign.sbatch <desenho.csv>'
#   (b) em lote, da raiz do repositório:
#         sbatch -p <partição> [--time=HH:MM:SS] experiments/runner/slurm/campaign.sbatch <desenho.csv> [plataforma.json]
# Etapas, todas no nó alocado: (1) compila para a GPU presente; (2) roda a suíte de corretude NESTA
# plataforma; (3) diagnóstico de interferência e regime de clock (confirma o aquecimento da DEC-020 nesta GPU);
# (4) só se os testes passarem, executa a campanha com o mesmo runner usado localmente.
# Se o Nix estiver disponível no nó, tudo roda no ambiente fixado pelo flake (DEC-018); senão, no do sistema,
# com as versões registradas no inventário de cada campanha.
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
design="${1:?uso: campaign.sbatch <desenho.csv> [plataforma.json]}"
platform="${2:-experiments/platforms/default.json}"

echo "job ${SLURM_JOB_ID:-?} partição ${SLURM_JOB_PARTITION:-?} nó $(hostname) arquitetura $(uname -m)"
if [[ -z "${IN_NIX_SHELL:-}" ]] && command -v nix >/dev/null 2>&1; then
  exec nix develop --command bash "$0" "$@"
fi
command -v cmake >/dev/null || { echo "cmake ausente no nó: ver environment/README.md (instalação no espaço do usuário)" >&2; exit 1; }
build_dir="$(environment/build.sh | tail -n 1)"
(cd "$build_dir" && ctest --output-on-failure)
python3 experiments/runner/interference_check.py --build-dir "$build_dir"
python3 experiments/runner/run_campaign.py --design "$design" --platform "$platform" --build-dir "$build_dir"
