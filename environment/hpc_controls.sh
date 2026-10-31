#!/usr/bin/env bash
# Controles de hardware que reduzem a variabilidade das medições (docs/06, DEC-021).
#
#   environment/hpc_controls.sh status [--gpu I]          estado atual (chave=valor), sem privilégios
#   sudo environment/hpc_controls.sh apply --state F [opções]
#   sudo environment/hpc_controls.sh restore --state F
#
# `apply` grava o estado anterior em F antes de alterar qualquer coisa, e `restore` o devolve. Cada passo é
# relatado (ok, falha ou sem suporte); nada muda sem que alguém execute `apply` como root. Em máquinas
# compartilhadas (PCAD), só com autorização da administração: sem ela, use `status` e deixe o runner
# registrar o estado (política "record"). `--dry-run` mostra o que seria feito, sem privilégios.
#
# Opções de apply:
#   --cpu-freq base|KHZ    governor performance, boost desligado e frequência fixa (mín. = máx.); padrão base
#   --no-cpu               não altera a CPU
#   --cstates-max N        desabilita os estados ociosos da CPU de índice > N (ex.: 1); padrão: não altera
#   --gpu I                índice da GPU (padrão 0); persistence mode é sempre ligado
#   --gpu-clock-mhz M      trava o clock gráfico/SM em M MHz (nvidia-smi -lgc M,M); padrão: não trava
#   --gpu-mem-clock-mhz M  trava o clock de memória em M MHz (nvidia-smi -lmc M,M), se a GPU permitir
#   --gpu-exclusive        modo de computação EXCLUSIVE_PROCESS (bloqueia outros processos de computação)
set -uo pipefail

CPU=/sys/devices/system/cpu
cmd="${1:-}"; [[ $# -gt 0 ]] && shift
state="" gpu=0 cpu_freq=base no_cpu=0 cstates_max="" gpu_clock="" gpu_mem_clock="" exclusive=0 dry=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --state) state="$2"; shift 2 ;;
    --gpu) gpu="$2"; shift 2 ;;
    --cpu-freq) cpu_freq="$2"; shift 2 ;;
    --no-cpu) no_cpu=1; shift ;;
    --cstates-max) cstates_max="$2"; shift 2 ;;
    --gpu-clock-mhz) gpu_clock="$2"; shift 2 ;;
    --gpu-mem-clock-mhz) gpu_mem_clock="$2"; shift 2 ;;
    --gpu-exclusive) exclusive=1; shift ;;
    --dry-run) dry=1; shift ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

policies() { ls -d "$CPU"/cpufreq/policy* 2>/dev/null; }
uniq_join() { sort -u | paste -sd, -; }
smi() { nvidia-smi -i "$gpu" "$@"; }
gpu_query() { smi --query-gpu="$1" --format=csv,noheader,nounits 2>/dev/null | head -1 | sed 's/^ *//'; }

# Escrita em /sys e chamadas ao nvidia-smi passam por aqui: --dry-run só mostra; erros são relatados.
put() {
  local file="$1" value="$2"
  if (( dry )); then echo "  [dry-run] $value > $file"; return 0; fi
  if echo "$value" >"$file" 2>/dev/null; then echo "  ok: $value > $file"; else echo "  FALHA: $value > $file" >&2; return 1; fi
}
run() {
  if (( dry )); then echo "  [dry-run] $*"; return 0; fi
  if "$@" >/dev/null 2>&1; then echo "  ok: $*"; else echo "  FALHA ou sem suporte: $*" >&2; return 1; fi
}

boost_file() {  # acpi-cpufreq/amd-pstate: cpufreq/boost (1 = ligado); intel_pstate: no_turbo (1 = desligado)
  if [[ -w "$CPU/cpufreq/boost" || -r "$CPU/cpufreq/boost" ]]; then echo "$CPU/cpufreq/boost boost"
  elif [[ -r "$CPU/intel_pstate/no_turbo" ]]; then echo "$CPU/intel_pstate/no_turbo no_turbo"
  fi
}

status() {
  echo "timestamp_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "hostname=$(hostname)"
  echo "cpu.model=$(awk -F: '/model name/{sub(/^ +/, "", $2); print $2; exit}' /proc/cpuinfo)"
  echo "cpu.online=$(cat "$CPU/online" 2>/dev/null)"
  echo "cpu.driver=$(cat "$CPU/cpu0/cpufreq/scaling_driver" 2>/dev/null || echo na)"
  local p; p="$(policies)"
  if [[ -n "$p" ]]; then
    echo "cpu.governor=$(for d in $p; do cat "$d/scaling_governor"; done | uniq_join)"
    echo "cpu.scaling_min_khz=$(for d in $p; do cat "$d/scaling_min_freq"; done | uniq_join)"
    echo "cpu.scaling_max_khz=$(for d in $p; do cat "$d/scaling_max_freq"; done | uniq_join)"
    echo "cpu.cur_khz_range=$(for d in $p; do cat "$d/scaling_cur_freq"; done | sort -n | sed -n '1p;$p' | paste -sd- -)"
  else
    echo "cpu.governor=na"
  fi
  local bf; bf="$(boost_file)"
  if [[ "$bf" == *" boost" ]]; then echo "cpu.boost=$(cat "${bf% *}")"
  elif [[ "$bf" == *" no_turbo" ]]; then echo "cpu.boost=$((1 - $(cat "${bf% *}")))"
  else echo "cpu.boost=na"; fi
  echo "cpu.smt=$(cat "$CPU/smt/control" 2>/dev/null || echo na)"
  local dis
  dis="$(for f in "$CPU"/cpu[0-9]*/cpuidle/state*/disable; do [[ -r "$f" && "$(cat "$f")" == 1 ]] && basename "$(dirname "$f")"; done | uniq_join)"
  echo "cpu.cstates_disabled=${dis:-none}"
  echo "load.avg=$(cut -d' ' -f1-3 /proc/loadavg)"
  if command -v nvidia-smi >/dev/null 2>&1; then
    local f
    for f in name uuid pci.bus_id persistence_mode compute_mode display_active pstate clocks.sm clocks.mem clocks.max.sm \
             clocks.max.mem power.limit power.default_limit temperature.gpu clocks_event_reasons.active; do
      echo "gpu.$f=$(gpu_query "$f")"
    done
    echo "gpu.compute_procs=$(smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null | grep -c .)"
    echo "gpu.graphics_procs=$(smi -q 2>/dev/null | grep -c -E 'Type +: +G')"
  else
    echo "gpu.name=na"
  fi
}

save_state() {
  {
    echo "# estado salvo por hpc_controls.sh apply em $(date -u +%Y-%m-%dT%H:%M:%SZ) ($(hostname))"
    local bf; bf="$(boost_file)"
    [[ -n "$bf" ]] && echo "boost_file=${bf% *}" && echo "boost_value=$(cat "${bf% *}")"
    local d
    for d in $(policies); do
      echo "$(basename "$d").governor=$(cat "$d/scaling_governor")"
      echo "$(basename "$d").min=$(cat "$d/scaling_min_freq")"
      echo "$(basename "$d").max=$(cat "$d/scaling_max_freq")"
    done
    local f
    for f in "$CPU"/cpu[0-9]*/cpuidle/state*/disable; do [[ -r "$f" ]] && echo "cstate:$f=$(cat "$f")"; done
    echo "gpu=$gpu"
    echo "gpu.persistence_mode=$(gpu_query persistence_mode)"
    echo "gpu.compute_mode=$(gpu_query compute_mode)"
    echo "gpu.locked_clocks=${gpu_clock:+1}"
    echo "gpu.locked_mem_clocks=${gpu_mem_clock:+1}"
  } >"$state"
}

target_khz() {  # frequência fixa da política: base (sem boost) ou valor dado em kHz
  local d="$1"
  if [[ "$cpu_freq" != base ]]; then echo "$cpu_freq"
  elif [[ -r "$d/base_frequency" ]]; then cat "$d/base_frequency"
  elif [[ -r "$d/scaling_available_frequencies" ]]; then tr ' ' '\n' <"$d/scaling_available_frequencies" | grep . | sort -n | tail -1
  else cat "$d/cpuinfo_max_freq"; fi
}

apply() {
  [[ -n "$state" ]] || { echo "apply exige --state ARQUIVO (para restaurar depois)" >&2; exit 2; }
  if (( ! dry )) && [[ "$(id -u)" != 0 ]]; then echo "apply exige root: sudo $0 apply ... (ou --dry-run)" >&2; exit 1; fi
  [[ -e "$state" ]] && { echo "$state já existe: restaure antes de aplicar de novo" >&2; exit 1; }
  save_state
  echo "estado anterior salvo em $state"
  local rc=0 d f
  if (( ! no_cpu )); then
    echo "CPU:"
    local bf; bf="$(boost_file)"
    if [[ "$bf" == *" boost" ]]; then put "${bf% *}" 0 || rc=1
    elif [[ "$bf" == *" no_turbo" ]]; then put "${bf% *}" 1 || rc=1
    else echo "  sem suporte: controle de boost não encontrado" >&2; rc=1; fi
    for d in $(policies); do
      put "$d/scaling_governor" performance || rc=1
      local t; t="$(target_khz "$d")"
      put "$d/scaling_min_freq" "$(cat "$d/cpuinfo_min_freq")" || rc=1
      put "$d/scaling_max_freq" "$t" || rc=1
      put "$d/scaling_min_freq" "$t" || rc=1
    done
    if [[ -n "$cstates_max" ]]; then
      for f in "$CPU"/cpu[0-9]*/cpuidle/state*/disable; do
        local k; k="$(basename "$(dirname "$f")")"; k="${k#state}"
        (( k > cstates_max )) && { put "$f" 1 || rc=1; }
      done
    fi
  fi
  echo "GPU $gpu:"
  run nvidia-smi -i "$gpu" -pm 1 || rc=1
  [[ -n "$gpu_clock" ]] && { run nvidia-smi -i "$gpu" -lgc "$gpu_clock,$gpu_clock" || rc=1; }
  [[ -n "$gpu_mem_clock" ]] && { run nvidia-smi -i "$gpu" -lmc "$gpu_mem_clock,$gpu_mem_clock" || rc=1; }
  (( exclusive )) && { run nvidia-smi -i "$gpu" -c EXCLUSIVE_PROCESS || rc=1; }
  (( rc )) && echo "atenção: algum controle não foi aplicado (ver acima); o runner registra o estado real" >&2
  return $rc
}

restore() {
  [[ -r "$state" ]] || { echo "restore exige --state ARQUIVO existente" >&2; exit 2; }
  if (( ! dry )) && [[ "$(id -u)" != 0 ]]; then echo "restore exige root: sudo $0 restore --state $state" >&2; exit 1; fi
  local -A s=()
  local k v
  while IFS='=' read -r k v; do [[ -z "$k" || "$k" == \#* ]] || s["$k"]="$v"; done <"$state"
  gpu="${s[gpu]:-0}"
  local rc=0 d p
  echo "GPU $gpu:"
  case "${s[gpu.compute_mode]:-Default}" in
    Exclusive_Process) run nvidia-smi -i "$gpu" -c EXCLUSIVE_PROCESS || rc=1 ;;
    Prohibited) run nvidia-smi -i "$gpu" -c PROHIBITED || rc=1 ;;
    *) run nvidia-smi -i "$gpu" -c DEFAULT || rc=1 ;;
  esac
  [[ -n "${s[gpu.locked_clocks]:-}" ]] && { run nvidia-smi -i "$gpu" -rgc || rc=1; }
  [[ -n "${s[gpu.locked_mem_clocks]:-}" ]] && { run nvidia-smi -i "$gpu" -rmc || rc=1; }
  [[ "${s[gpu.persistence_mode]:-}" == Disabled ]] && { run nvidia-smi -i "$gpu" -pm 0 || rc=1; }
  echo "CPU:"
  for d in $(policies); do
    p="$(basename "$d")"
    [[ -n "${s[$p.min]:-}" ]] || continue
    put "$d/scaling_min_freq" "$(cat "$d/cpuinfo_min_freq")" || rc=1
    put "$d/scaling_max_freq" "${s[$p.max]}" || rc=1
    put "$d/scaling_min_freq" "${s[$p.min]}" || rc=1
    put "$d/scaling_governor" "${s[$p.governor]}" || rc=1
  done
  [[ -n "${s[boost_file]:-}" ]] && { put "${s[boost_file]}" "${s[boost_value]}" || rc=1; }
  for k in "${!s[@]}"; do
    [[ "$k" == cstate:* ]] && { put "${k#cstate:}" "${s[$k]}" || rc=1; }
  done
  (( ! dry && ! rc )) && mv "$state" "$state.restored" && echo "estado restaurado; $state renomeado para $state.restored"
  return $rc
}

case "$cmd" in
  status) status ;;
  apply) apply; rc=$?; (( dry )) || { echo "--- estado atual"; status; }; exit $rc ;;
  restore) restore ;;
  *) sed -n '2,24p' "$0"; exit 2 ;;
esac
