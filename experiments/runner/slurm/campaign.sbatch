#!/usr/bin/env bash
#SBATCH --job-name=stencil-campaign
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --time=01:00:00
#SBATCH --output=slurm-%x-%j.out
# Campanha em nó de computação do PCAD (partições tupi = RTX 4090 e poti = RTX 4070, x86_64; grace = L40S,
# aarch64; o nó de login bloqueia gcc/nvcc). Política do PCAD: nada roda no frontend. Duas formas de uso:
#   (a) preferida — o usuário aloca o nó (salloc) e a execução é feita por túnel SSH direto ao nó:
#         ssh -J gppd-hpc <nó> 'cd <repositório> && bash experiments/runner/slurm/campaign.sbatch <desenho.csv> [plataforma.json]'
#   (b) em lote, da raiz do repositório:
#         sbatch -p <partição> [--time=HH:MM:SS] experiments/runner/slurm/campaign.sbatch <desenho.csv> [plataforma.json]
#   Argumentos depois da plataforma vão para o runner (ex.: --select replicate=1, --campaign-id ID, --resume).
#   STENCIL_ERROR_LIMITS=1: depois da campanha, error_limits.py para os workloads do desenho (DEC-024) ou, com
#   STENCIL_LIMITS_WORKLOADS=a,b,c, para esses (a varredura de malhas tem workloads demais; DEC-028).
#   STENCIL_SKIP_DIAGNOSTIC=1: pula interference_check.py (ex.: numa retomada, com o diagnóstico já feito).
#   STENCIL_SKIP_TESTS=1: pula a suíte de testes, já executada com o mesmo build na mesma sessão
#   (environment/isolated_session.sh roda a suíte antes de pôr a GPU em modo exclusivo).
#   STENCIL_IMAGE_ARCHIVE=<arquivo.tar[.gz]>: com podman, carrega a imagem se ela ainda não estiver no nó (o
#   armazenamento do Podman é local a cada nó), conferindo antes o SHA-256 de <arquivo>.sha256, se existir.
#   STENCIL_NCU_HOST=<pasta>: um CUDA do nó com bin/ncu (ex.: /usr/local/cuda-13.1), montado no contêiner para os perfis
#   de kernel do executor unificado (a imagem não traz o Nsight Compute).
#   STENCIL_JOB_END_EPOCH=<segundos>: fim do job, repassado ao contêiner; o executor unificado não começa uma fase que
#   não termine antes dele (factorial.sbatch a define; DEC-039). STENCIL_STOP_MARGIN_S: a reserva antes desse fim.
# O executor vem do desenho (common.py design-runner; DEC-039): um desenho unificado (DEC-038) roda em run_experiment.py,
# com a semente de cada réplica e as fases de evidência; os demais, em run_campaign.py.
#
# Etapas: (0) no nó, fora de qualquer contêiner, aplica os controles de controls.apply da plataforma
# (environment/hpc_controls.sh, backend pcad: cpufreq-set, boost, gpu_control/gpu_powerlimit, que exigem o job
# Slurm) e os restaura ao sair, mesmo em caso de erro; (1) compila para a GPU presente; (2) roda a suíte de
# corretude NESTA plataforma; (3) diagnóstico de interferência e regime de clock (confirma o aquecimento da
# DEC-020 nesta GPU); (4) só se os testes passarem, executa a campanha com o mesmo runner usado localmente.
#
# Ambiente de software (DEC-018), na ordem: STENCIL_CONTAINER, se definida — "podman:<imagem>" (ex.:
# podman:gpu-stencil-env:nixpkgs-<rev>, carregada com `podman load`) ou "apptainer:<arquivo.sif>" —; senão o
# shell .#node do flake, se houver Nix no nó; senão as ferramentas do sistema, com as versões registradas no
# inventário de cada campanha. A imagem: nix build .#container (environment/README.md).
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)}"
self="experiments/runner/slurm/campaign.sbatch"
source environment/reprohpc_runtime.sh
stencil_reprohpc_runtime

if [[ "${1:-}" != --inner ]]; then
  design="${1:?uso: campaign.sbatch <desenho.csv> [plataforma.json] [opções do runner...]}"
  platform="${2:-experiments/platforms/default.json}"
  runner_args=("${@:3}")
  echo "job ${SLURM_JOB_ID:-?} partição ${SLURM_JOB_PARTITION:-?} nó $(hostname) arquitetura $(uname -m)"

  # (0) Controles de hardware, aplicados no nó; o runner registra o estado observado (controls.expect).
  read -r -a apply_opts < <(python3 -c 'import json, sys
c = json.load(open(sys.argv[1])).get("controls") or {}
print(" ".join(c.get("apply") or []))' "$platform")
  if (( ${#apply_opts[@]} )); then
    state="$(mktemp -d)/controls.state"
    trap 'environment/hpc_controls.sh restore --state "$state" || true' EXIT
    environment/hpc_controls.sh apply --state "$state" "${apply_opts[@]}" \
      || echo "aviso: algum controle não foi aplicado; ver o estado registrado na campanha" >&2
  fi

  inner=(bash "$self" --inner "$design" "$platform" "${STENCIL_ERROR_LIMITS:-0}" "${STENCIL_SKIP_DIAGNOSTIC:-0}"
         "${STENCIL_SKIP_TESTS:-0}" "${runner_args[@]}")
  case "${STENCIL_CONTAINER:-}" in
    podman:*)
      image="${STENCIL_CONTAINER#podman:}"
      if ! podman image exists "$image"; then
        archive="${STENCIL_IMAGE_ARCHIVE:?imagem $image ausente neste nó: defina STENCIL_IMAGE_ARCHIVE ou use podman load}"
        # Conferência obrigatória do arquivo da imagem (DEC-041, achado P2).
        [[ -f "$archive.sha256" ]] || { echo "imagem sem $archive.sha256: conferência obrigatória" >&2; exit 2; }
        (cd "$(dirname "$archive")" && sha256sum -c "$(basename "$archive").sha256") || { echo "imagem corrompida: $archive" >&2; exit 2; }
        gzip -dcf "$archive" | podman load  # descomprimido antes: o podman 4.3 do PCAD recusa o .tar.gz (DIFF-26)
      fi
      # ID da imagem para a campanha, que recusa retomar com outra (achado P2); rótulo do job para o fim dele (R6).
      STENCIL_IMAGE_ID="$(podman image inspect --format '{{.Id}}' "$image" 2>/dev/null)"
      export STENCIL_IMAGE_ID
      # Nsight Compute do nó (STENCIL_NCU_HOST=<pasta de um CUDA do nó, com bin/ncu>): a imagem não o traz, e sem ele os
      # perfis de kernel ficam ncu_unavailable. Montado só para leitura, no mesmo caminho; o executor o recebe em STENCIL_NCU.
      ncu_mount=()
      if [[ -n "${STENCIL_NCU_HOST:-}" ]]; then
        [[ -x "$STENCIL_NCU_HOST/bin/ncu" ]] || { echo "STENCIL_NCU_HOST sem bin/ncu executável: $STENCIL_NCU_HOST" >&2; exit 2; }
        ncu_mount=(-v "$STENCIL_NCU_HOST:$STENCIL_NCU_HOST:ro" -e "STENCIL_NCU=$STENCIL_NCU_HOST/bin/ncu")
      fi
      podman run --rm --label "stencil.job=${SLURM_JOB_ID:-none}" --device nvidia.com/gpu=all --hostname "$(hostname -s)" \
        -v "$PWD:/work" -w /work "${ncu_mount[@]}" "${reprohpc_podman_args[@]}" \
        -e SLURM_JOB_ID -e SLURM_JOB_PARTITION -e SLURM_JOB_NODELIST -e STENCIL_LIMITS_WORKLOADS -e STENCIL_JOB_END_EPOCH \
        -e STENCIL_STOP_MARGIN_S -e STENCIL_IMAGE_ID -e STENCIL_TESTED_BINARIES \
        "$image" "${inner[@]}" ;;
    apptainer:*)
      apptainer exec --cleanenv --nv "${reprohpc_apptainer_args[@]}" \
        --env "SLURM_JOB_ID=${SLURM_JOB_ID:-},SLURM_JOB_PARTITION=${SLURM_JOB_PARTITION:-},STENCIL_JOB_END_EPOCH=${STENCIL_JOB_END_EPOCH:-},STENCIL_STOP_MARGIN_S=${STENCIL_STOP_MARGIN_S:-1500}" \
        "${STENCIL_CONTAINER#apptainer:}" stencil-env "${inner[@]}" ;;
    "")
      if command -v nix >/dev/null 2>&1; then nix develop .#node --command "${inner[@]}"; else "${inner[@]}"; fi ;;
    *) echo "STENCIL_CONTAINER inválido: $STENCIL_CONTAINER (podman:<imagem> ou apptainer:<sif>)" >&2; exit 2 ;;
  esac
  exit $?
fi

# Etapas (1)-(4), no ambiente escolhido.
shift
design="$1" platform="$2" limits="$3" skip_diag="$4" skip_tests="$5"
shift 5
if [[ -n "${STENCIL_IMAGE:-}" ]]; then echo "ambiente: contêiner $STENCIL_IMAGE"
elif [[ -n "${IN_NIX_SHELL:-}" ]]; then echo "ambiente: nix develop .#node"
else echo "ambiente: ferramentas do sistema"; fi
command -v cmake >/dev/null || { echo "cmake ausente: ver environment/README.md (Nix ou imagem OCI)" >&2; exit 1; }
build_dir="$(environment/build.sh | tail -n 1)"
[[ "$skip_tests" == 1 ]] || (cd "$build_dir" && ctest --output-on-failure)
# --output-root e --workloads do runner valem também para o diagnóstico e os limites de erro.
out_root=() catalogs=() args=("$@")
for ((i = 0; i < ${#args[@]} - 1; i++)); do
  case "${args[i]}" in
    --output-root) out_root=(--output-root "${args[i + 1]}") ;;
    --workloads) catalogs+=(--workloads "${args[i + 1]}") ;;
  esac
done
[[ "$skip_diag" == 1 ]] || python3 experiments/runner/interference_check.py --build-dir "$build_dir" "${out_root[@]}"
# Falhas de linhas do desenho ficam registradas em runs.csv e não impedem os limites de erro; o código de saída
# final é o da campanha (ou o dos limites, se só eles falharem).
rc=0
runner="$(python3 experiments/runner/common.py design-runner "$design")"
echo "executor: $runner"
python3 "$runner" --design "$design" --platform "$platform" --build-dir "$build_dir" "$@" || rc=$?
if [[ "$limits" == 1 ]]; then
  if [[ -n "${STENCIL_LIMITS_WORKLOADS:-}" ]]; then
    IFS=, read -r -a workloads <<<"$STENCIL_LIMITS_WORKLOADS"
  else
    mapfile -t workloads < <(python3 -c 'import csv, sys
print("\n".join(sorted({r["workload_id"] for r in csv.DictReader(open(sys.argv[1]))})))' "$design")
  fi
  ids=()
  for w in "${workloads[@]}"; do ids+=(--workload-id "$w"); done
  lrc=0
  python3 experiments/runner/error_limits.py --build-dir "$build_dir" "${ids[@]}" "${catalogs[@]}" "${out_root[@]}" \
    || lrc=$?
  (( rc )) || rc=$lrc
fi
exit "$rc"
