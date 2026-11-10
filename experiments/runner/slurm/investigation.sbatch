#!/usr/bin/env bash
#SBATCH --job-name=stencil-investigation
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --qos=short
#SBATCH --time=04:00:00
#SBATCH --signal=B:USR1@1200
#SBATCH --output=stencil-investigation-%j.out
#SBATCH --propagate=NONE
# Investigação dirigida (DEC-041; docs/09, seção 9): a fase 4 sob demanda (perfil, campos com diagnósticos, evolução do
# erro) e a fase 1 avulsa (limites temporais), num job e numa campanha separados das medições. O desenho vem de
# experiments/design/investigation_design.py, a partir da lista de investigação da análise, e tem de estar no commit (a
# orquestração e o desenho são os do commit, como em factorial.sbatch). Da raiz do repositório no PCAD:
#
#   STENCIL_DESIGN=experiments/design/investigation_<nome>.csv sbatch -p <partição> -w <nó> \
#       experiments/runner/slurm/investigation.sbatch
#
# O resto é o fluxo de factorial.sbatch: verificação prévia, cópia de trabalho no disco do nó, sessão do PCAD (controles,
# imagem, build, trava), run_investigation.py (escolhido pelo desenho, common.design_runner), cópia final para
# ~/stencil-investigation/<commit>/<nó>/ e dados em results/raw/<commit7>-investigation-<nó>-<UTC>/. Sem o diagnóstico de
# interferência (nada aqui é medição de desempenho). Para o Nsight Compute do nó: STENCIL_NCU_HOST=<CUDA com bin/ncu>.
set -uo pipefail
[[ -n "${STENCIL_DESIGN:-}" ]] || { echo "defina STENCIL_DESIGN=<desenho de investigação no commit>" >&2; exit 2; }
export STENCIL_SKIP_DIAGNOSTIC=1 STENCIL_RESUME_SKIP_TESTS="${STENCIL_RESUME_SKIP_TESTS:-1}"
exec bash "${SLURM_SUBMIT_DIR:-$PWD}/experiments/runner/slurm/factorial.sbatch"
