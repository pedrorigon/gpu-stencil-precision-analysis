#!/usr/bin/env bash
# Inventário do ambiente de execução (somente leitura, sem privilégios), gravado em <outdir>/.
# Usado pelo runner no início e no fim de cada campanha; ferramentas ausentes são registradas como tal
# (arquivo com "indisponível"), nunca substituídas por valores supostos.
# Uso: environment/collect_env.sh <outdir> [build_dir]
set -uo pipefail

out="${1:?uso: collect_env.sh <outdir> [build_dir]}"
build="${2:-}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$out"

cap() {  # cap <arquivo> <comando...>: grava stdout+stderr e o código de saída
  local f="$out/$1"; shift
  if command -v "$1" >/dev/null 2>&1; then
    { "$@"; echo "# exit=$?"; } >"$f" 2>&1
  else
    echo "indisponível: $1" >"$f"
  fi
}

date -u +%Y-%m-%dT%H:%M:%SZ >"$out/timestamp_utc.txt"
cap hostname.txt hostname
cap uname.txt uname -a
cap os-release.txt cat /etc/os-release
cap lscpu.txt lscpu
cap meminfo.txt cat /proc/meminfo
cap free.txt free -b
cap uptime_load.txt cat /proc/loadavg
# Máscara de afinidade herdada (o runner fixa os processos medidos dentro dela) e estado dos controles.
cap affinity.txt grep -E '^(Cpus|Mems)_allowed_list' /proc/self/status
cap hpc_controls.txt "$root/environment/hpc_controls.sh" status
cap nvidia-smi-q.txt nvidia-smi -q
cap nvidia-smi-topo.txt nvidia-smi topo -m
cap nvidia-smi-query.csv nvidia-smi --format=csv \
  --query-gpu=index,name,uuid,pci.bus_id,driver_version,vbios_version,compute_cap,memory.total,memory.used,persistence_mode,pstate,temperature.gpu,clocks.sm,clocks.mem,clocks.max.sm,clocks.max.mem,power.draw,power.limit,display_active,compute_mode
cap nvidia-smi-apps.csv nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
# Monitores e taxas de atualização: o ambiente gráfico compete pela GPU que controla o display
# (processos gráficos aparecem como tipo G em nvidia-smi-q.txt). Sem servidor gráfico, fica o erro registrado.
cap xrandr.txt xrandr --current
cap gcc.txt gcc --version
cap cmake.txt cmake --version
cap python3.txt python3 --version
cap Rscript.txt Rscript --version
# Só as variáveis que afetam compilação e execução: o inventário é versionado (DEC-015), e o ambiente
# completo pode conter credenciais. Nomes com aparência de segredo são removidos mesmo assim.
env | LC_ALL=C sort \
  | grep -E '^(CUDA|NVIDIA|__NV|LD_LIBRARY_PATH|LD_PRELOAD|PATH|CPATH|LIBRARY_PATH|OMP_|SLURM_|LC_|LANG|TZ|CC|CXX|CMAKE|NIX|IN_NIX_SHELL|STENCIL_|SINGULARITY|APPTAINER|container|MODULEPATH|LOADEDMODULES|PYTHON|R_)[A-Za-z0-9_]*=' \
  | grep -v -E '^[^=]*(TOKEN|SECRET|PASS|KEY|CREDENTIAL|COOKIE|AUTH)' >"$out/env.txt" || true

# Controle de frequência da CPU (leitura apenas)
{
  for f in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
    [[ -r "$f" ]] && echo "$f $(cat "$f")"
  done
  [[ -r /sys/devices/system/cpu/cpufreq/boost ]] && echo "boost $(cat /sys/devices/system/cpu/cpufreq/boost)"
  [[ -r /sys/devices/system/cpu/intel_pstate/no_turbo ]] && echo "intel_no_turbo $(cat /sys/devices/system/cpu/intel_pstate/no_turbo)"
} >"$out/cpufreq.txt" 2>&1
[[ -s "$out/cpufreq.txt" ]] || echo "indisponível: /sys/devices/system/cpu/*/cpufreq" >"$out/cpufreq.txt"

# Escalonador (se houver)
{
  echo "SLURM_JOB_ID=${SLURM_JOB_ID:-} SLURM_JOB_PARTITION=${SLURM_JOB_PARTITION:-} SLURM_JOB_NODELIST=${SLURM_JOB_NODELIST:-}"
  if [[ -n "${SLURM_JOB_ID:-}" ]] && command -v scontrol >/dev/null 2>&1; then scontrol show job "$SLURM_JOB_ID"; fi
} >"$out/scheduler.txt" 2>&1

# Código-fonte
{
  echo "commit $(git -C "$root" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "branch $(git -C "$root" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
  echo "--- status (alterados e não versionados, fora das saídas data/ e results/; DEC-026)"
  git -C "$root" status --porcelain --untracked-files=all -- . ':(exclude)data' ':(exclude)results' 2>/dev/null
} >"$out/git.txt" 2>&1
git -C "$root" diff HEAD >"$out/git-diff.patch" 2>/dev/null || true

# Build usado
if [[ -n "$build" && -d "$build" ]]; then
  grep -E '^(CMAKE_CUDA_COMPILER|CMAKE_CUDA_ARCHITECTURES|CMAKE_BUILD_TYPE|CMAKE_CXX_COMPILER):' "$build/CMakeCache.txt" >"$out/build-cache.txt" 2>&1
  nvcc="$(sed -n 's/^CMAKE_CUDA_COMPILER:[A-Z]*=//p' "$build/CMakeCache.txt")"
  [[ -x "$nvcc" ]] && "$nvcc" --version >"$out/nvcc.txt" 2>&1
  (cd "$build" && sha256sum hotspot3d hotspot3d_nofma stencil_compare fletcher*/fletcher_CUDA 2>/dev/null) >"$out/binaries.sha256"
  command -v ldd >/dev/null 2>&1 && ldd "$build/hotspot3d" >"$out/ldd-hotspot3d.txt" 2>&1
fi
exit 0
