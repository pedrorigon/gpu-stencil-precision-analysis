#!/usr/bin/env bash
# Controles de hardware que reduzem a variabilidade das medições (docs/06, DEC-021).
#
#   environment/hpc_controls.sh status [--gpu I]     estado atual (chave=valor), sem privilégios
#   environment/hpc_controls.sh clocks [--gpu I]     pares de clock (memória, gráfico) aceitos pela GPU
#   [sudo] environment/hpc_controls.sh apply --state F [opções]
#   [sudo] environment/hpc_controls.sh restore --state F
#
# `apply` grava o estado anterior em F antes de alterar qualquer coisa, e `restore` o devolve. Cada passo é
# relatado (ok, falha ou sem suporte). Dois mecanismos (--backend; padrão auto):
#   sysfs  escrita em /sys e nvidia-smi; exige root (máquina própria; environment/README.md §4.2).
#   pcad   mecanismos do PCAD para usuários, sem root (https://gppd-hpc.inf.ufrgs.br/, "Comandos especiais e
#          administrativos"): cpufreq-set (governor e frequência), /sys/devices/system/cpu/cpufreq/boost,
#          `sudo /sbin/sysctl kernel.numa_balancing=N` e, dentro de um job Slurm, gpu_control (clocks) e
#          gpu_powerlimit (potência), que ligam o persistence mode e são desfeitos pelo epilog do job. As
#          configurações de CPU voltam ao padrão no início de cada alocação. auto escolhe pcad se gpu_control existir.
# Em máquinas compartilhadas sem esses mecanismos, só com autorização da administração: sem ela, use `status`
# e deixe o runner registrar o estado (política "record"). `--dry-run` mostra o que seria feito.
#
# Opções de apply:
#   --cpu-freq base|KHZ    governor performance, boost desligado e frequência fixa (mín. = máx.); padrão base
#   --no-cpu               não altera a CPU
#   --cstates-max N        (sysfs) desabilita os estados ociosos da CPU de índice > N (ex.: 1); padrão: não altera
#   --numa-balancing 0|1   balanceamento automático de NUMA do kernel; padrão: não altera
#   --gpu I                índice da GPU (padrão 0)
#   --gpu-clock-mhz M      trava o clock gráfico em M MHz, que tem de estar entre os aceitos (subcomando clocks);
#                          o driver descarta em silêncio pares não aceitos, por isso a validação prévia
#   --gpu-mem-clock-mhz M  trava também o clock de memória (o par memória/gráfico tem de ser aceito)
#   --gpu-power-limit-w W  limite de potência da GPU em W
#   --gpu-exclusive        (sysfs) modo de computação EXCLUSIVE_PROCESS (bloqueia outros processos de computação)
#   --backend auto|sysfs|pcad
# A trava de clock não pode ser lida de volta: confirme-a sob carga (clock SM constante e igual a M na região
# medida; experiments/runner/interference_check.py e controls.expect_sm_clock_mhz da plataforma).
set -uo pipefail

CPU="${STENCIL_SYSFS_CPU:-/sys/devices/system/cpu}"  # STENCIL_SYSFS_CPU: só nos testes (árvore sysfs falsa)
cmd="${1:-}"; [[ $# -gt 0 ]] && shift
state="" gpu=0 cpu_freq=base no_cpu=0 cstates_max="" numa="" gpu_clock="" gpu_mem_clock="" power="" exclusive=0
dry=0 backend=auto
while [[ $# -gt 0 ]]; do
  case "$1" in
    --state) state="$2"; shift 2 ;;
    --gpu) gpu="$2"; shift 2 ;;
    --cpu-freq) cpu_freq="$2"; shift 2 ;;
    --no-cpu) no_cpu=1; shift ;;
    --cstates-max) cstates_max="$2"; shift 2 ;;
    --numa-balancing) numa="$2"; shift 2 ;;
    --gpu-clock-mhz) gpu_clock="$2"; shift 2 ;;
    --gpu-mem-clock-mhz) gpu_mem_clock="$2"; shift 2 ;;
    --gpu-power-limit-w) power="$2"; shift 2 ;;
    --gpu-exclusive) exclusive=1; shift ;;
    --backend) backend="$2"; shift 2 ;;
    --dry-run) dry=1; shift ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done
if [[ "$backend" == auto ]]; then
  if command -v gpu_control >/dev/null 2>&1; then backend=pcad; else backend=sysfs; fi
fi
[[ "$backend" == sysfs || "$backend" == pcad ]] || { echo "--backend deve ser auto, sysfs ou pcad" >&2; exit 2; }
[[ -z "$gpu_mem_clock" || -n "$gpu_clock" ]] || { echo "--gpu-mem-clock-mhz exige --gpu-clock-mhz" >&2; exit 2; }

policies() { ls -d "$CPU"/cpufreq/policy* 2>/dev/null; }
uniq_join() { sort -u | paste -sd, -; }
smi() { nvidia-smi -i "$gpu" "$@"; }
gpu_query() { smi --query-gpu="$1" --format=csv,noheader,nounits 2>/dev/null | head -1 | sed 's/^ *//'; }

# Escrita em /sys e chamadas a programas passam por aqui: --dry-run só mostra; erros são relatados.
put() {
  local file="$1" value="$2"
  if (( dry )); then echo "  [dry-run] $value > $file"; return 0; fi
  if echo "$value" >"$file" 2>/dev/null; then echo "  ok: $value > $file"; else echo "  FALHA: $value > $file" >&2; return 1; fi
}
run() {
  if (( dry )); then echo "  [dry-run] $*"; return 0; fi
  if "$@" >/dev/null 2>&1; then echo "  ok: $*"; else echo "  FALHA ou sem suporte: $*" >&2; return 1; fi
}
unsupported() { echo "  sem suporte no backend $backend (exige root): $*" >&2; return 1; }

boost_file() {  # acpi-cpufreq/amd-pstate: cpufreq/boost (1 = ligado); intel_pstate: no_turbo (1 = desligado)
  if [[ -w "$CPU/cpufreq/boost" || -r "$CPU/cpufreq/boost" ]]; then echo "$CPU/cpufreq/boost boost"
  elif [[ -r "$CPU/intel_pstate/no_turbo" ]]; then echo "$CPU/intel_pstate/no_turbo no_turbo"
  fi
}

# Frequência nominal ACPI CPPC (a base, sem boost) da primeira CPU de uma política, em kHz; falha se o nó não a
# publicar. É o equivalente da base_frequency do intel_pstate em drivers como o cppc_cpufreq (ARM, ex.: Grace; DEC-033).
nominal_khz() {
  local cpu mhz
  cpu="$(awk '{print $1; exit}' "$1/affected_cpus" 2>/dev/null)"
  mhz="$(cat "$CPU/cpu${cpu:-0}/acpi_cppc/nominal_freq" 2>/dev/null)"
  if ! [[ "$mhz" =~ ^[0-9]+$ ]] || (( mhz == 0 )); then return 1; fi
  echo $(( mhz * 1000 ))
}

# Pares (memória, gráfico) aceitos; supported_clock G [M]: G aceito com a memória M (padrão: a maior, a usada
# sob carga quando só o clock gráfico é travado).
supported_pairs() { smi --query-supported-clocks=memory,graphics --format=csv,noheader,nounits 2>/dev/null | tr -d ' '; }
supported_clock() {
  supported_pairs | awk -F, -v g="$1" -v m="${2:-}" '
    { pair[NR] = $0; if ($1 + 0 > top) top = $1 + 0 }
    END { want = (m == "" ? top : m); for (i in pair) { split(pair[i], f, ","); if (f[1] + 0 == want && f[2] + 0 == g) exit 0 }; exit 1 }'
}

clocks() {
  local pairs; pairs="$(supported_pairs)"
  [[ -n "$pairs" ]] || { echo "consulta de clocks aceitos indisponível (nvidia-smi --query-supported-clocks)" >&2; return 1; }
  echo "$pairs" | awk -F, '{ n[$1]++; if (!($1 in hi) || $2 + 0 > hi[$1]) hi[$1] = $2 + 0; if (!($1 in lo) || $2 + 0 < lo[$1]) lo[$1] = $2 + 0 }
    END { for (m in n) printf "memória %s MHz: %d clocks gráficos aceitos, de %s a %s MHz\n", m, n[m], lo[m], hi[m] }' | sort -t' ' -k2 -rn
  echo "lista completa: nvidia-smi -i $gpu --query-supported-clocks=memory,graphics --format=csv"
}

status() {
  echo "timestamp_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "hostname=$(hostname)"
  echo "controls.backend=$backend"
  echo "cpu.model=$(awk -F: '/model name/{sub(/^ +/, "", $2); print $2; exit}' /proc/cpuinfo)"
  echo "cpu.online=$(cat "$CPU/online" 2>/dev/null)"
  echo "cpu.driver=$(cat "$CPU/cpu0/cpufreq/scaling_driver" 2>/dev/null || echo na)"
  local p; p="$(policies)"
  if [[ -n "$p" ]]; then
    echo "cpu.governor=$(for d in $p; do cat "$d/scaling_governor"; done | uniq_join)"
    echo "cpu.governors_available=$(tr ' ' '\n' <"$(echo "$p" | head -n 1)/scaling_available_governors" 2>/dev/null | grep . | paste -sd, -)"
    echo "cpu.scaling_min_khz=$(for d in $p; do cat "$d/scaling_min_freq"; done | uniq_join)"
    echo "cpu.scaling_max_khz=$(for d in $p; do cat "$d/scaling_max_freq"; done | uniq_join)"
    echo "cpu.cur_khz_range=$(for d in $p; do cat "$d/scaling_cur_freq"; done | sort -n | sed -n '1p;$p' | paste -sd- -)"
  else
    echo "cpu.governor=na"
  fi
  local bf; bf="$(boost_file)"
  if [[ "$bf" == *" boost" ]]; then echo "cpu.boost=$(cat "${bf% *}")"
  elif [[ "$bf" == *" no_turbo" ]]; then echo "cpu.boost=$((1 - $(cat "${bf% *}")))"
  else  # sem arquivo de boost: o equivalente é o limite de frequência na nominal (DEC-033); sem a nominal, na
    local d nom over=0 known=0
    for d in $p; do
      nom="$(nominal_khz "$d")" || continue
      known=1
      if (( $(cat "$d/scaling_max_freq") > nom )); then over=1; fi
    done
    if (( known )); then
      echo "cpu.boost=$over"
      echo "cpu.boost_control=scaling_max_freq<=acpi_cppc/nominal_freq"
    else
      echo "cpu.boost=na"
    fi
  fi
  echo "cpu.smt=$(cat "$CPU/smt/control" 2>/dev/null || echo na)"
  local dis
  dis="$(for f in "$CPU"/cpu[0-9]*/cpuidle/state*/disable; do [[ -r "$f" && "$(cat "$f")" == 1 ]] && basename "$(dirname "$f")"; done | uniq_join)"
  echo "cpu.cstates_disabled=${dis:-none}"
  echo "kernel.numa_balancing=$(cat /proc/sys/kernel/numa_balancing 2>/dev/null || echo na)"
  echo "load.avg=$(cut -d' ' -f1-3 /proc/loadavg)"
  if command -v nvidia-smi >/dev/null 2>&1; then
    local f
    for f in name uuid pci.bus_id persistence_mode compute_mode display_active pstate clocks.sm clocks.mem clocks.max.sm \
             clocks.max.mem power.limit power.default_limit power.min_limit power.max_limit temperature.gpu \
             clocks_event_reasons.active; do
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
    echo "backend=$backend"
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
    [[ -n "$numa" ]] && echo "numa_balancing=$(cat /proc/sys/kernel/numa_balancing 2>/dev/null)"
    echo "gpu=$gpu"
    echo "gpu.persistence_mode=$(gpu_query persistence_mode)"
    echo "gpu.compute_mode=$(gpu_query compute_mode)"
    echo "gpu.power_limit_w=$(gpu_query power.limit)"
    echo "gpu.power_limit_set=${power:+1}"
    echo "gpu.locked_clocks=${gpu_clock:+1}"
    echo "gpu.locked_mem_clocks=${gpu_mem_clock:+1}"
  } >"$state"
}

target_khz() {  # frequência fixa da política: base (sem boost) ou valor dado em kHz
  local d="$1"
  if [[ "$cpu_freq" != base ]]; then echo "$cpu_freq"
  elif [[ -r "$d/base_frequency" ]]; then cat "$d/base_frequency"
  elif [[ -r "$d/scaling_available_frequencies" ]]; then tr ' ' '\n' <"$d/scaling_available_frequencies" | grep . | sort -n | tail -1
  elif nominal_khz "$d"; then :  # ACPI CPPC (ARM): a nominal é a base (DEC-033)
  else cat "$d/cpuinfo_max_freq"; fi
}

# Governor e limites de uma política (mínimo levado ao piso antes, para nunca ficar mín. > máx.).
set_policy() {
  local d="$1" gov="$2" min="$3" max="$4" floor rc=0 c
  floor="$(cat "$d/cpuinfo_min_freq")"
  if [[ "$backend" == sysfs ]]; then
    put "$d/scaling_min_freq" "$floor" || rc=1
    put "$d/scaling_max_freq" "$max" || rc=1
    put "$d/scaling_min_freq" "$min" || rc=1
    put "$d/scaling_governor" "$gov" || rc=1
  else
    for c in $(cat "$d/affected_cpus"); do
      run cpufreq-set -c "$c" -d "$floor" || rc=1
      run cpufreq-set -c "$c" -u "$max" || rc=1
      run cpufreq-set -c "$c" -g "$gov" -d "$min" -u "$max" || rc=1
    done
  fi
  return $rc
}

set_numa() {
  if [[ "$backend" == sysfs ]]; then put /proc/sys/kernel/numa_balancing "$1"
  else run sudo -n /sbin/sysctl "kernel.numa_balancing=$1"; fi
}

need_slurm_job() {
  [[ "$backend" == sysfs || -n "${SLURM_JOB_ID:-}" ]] && return 0
  echo "  FALHA: gpu_control e gpu_powerlimit só funcionam dentro de um job Slurm (SLURM_JOB_ID)" >&2
  return 1
}

apply() {
  [[ -n "$state" ]] || { echo "apply exige --state ARQUIVO (para restaurar depois)" >&2; exit 2; }
  if (( ! dry )) && [[ "$backend" == sysfs && "$(id -u)" != 0 ]]; then
    echo "apply com o backend sysfs exige root: sudo $0 apply ... (ou --dry-run)" >&2; exit 1
  fi
  [[ -e "$state" ]] && { echo "$state já existe: restaure antes de aplicar de novo" >&2; exit 1; }
  if [[ -n "$gpu_clock" ]] && ! supported_clock "$gpu_clock" "$gpu_mem_clock"; then
    echo "clock ${gpu_mem_clock:+de memória $gpu_mem_clock MHz e }gráfico $gpu_clock MHz não aceito pela GPU $gpu" \
         "(ver: $0 clocks --gpu $gpu); nada foi alterado" >&2
    exit 2
  fi
  if (( dry )); then  # nada é gravado: um arquivo de estado de dry-run bloquearia o apply real
    echo "[dry-run] o estado anterior seria salvo em $state (backend $backend):"
    state=/dev/stdout save_state
  else
    save_state
    echo "estado anterior salvo em $state (backend $backend)"
  fi
  local rc=0 d f
  if (( ! no_cpu )); then
    echo "CPU:"
    local bf; bf="$(boost_file)"
    if [[ "$bf" == *" boost" ]]; then put "${bf% *}" 0 || rc=1
    elif [[ "$bf" == *" no_turbo" ]]; then put "${bf% *}" 1 || rc=1
    elif [[ "$cpu_freq" == base ]] && nominal_khz "$(policies | head -n 1)" >/dev/null; then
      echo "  boost: sem arquivo de controle; desligado pelo limite de frequência na nominal (equivalente; DEC-033)"
    else echo "  sem suporte: controle de boost não encontrado" >&2; rc=1; fi
    for d in $(policies); do
      local t; t="$(target_khz "$d")"
      set_policy "$d" performance "$t" "$t" || rc=1
    done
    if [[ -n "$cstates_max" ]]; then
      if [[ "$backend" == pcad ]]; then unsupported "--cstates-max" || rc=1
      else
        for f in "$CPU"/cpu[0-9]*/cpuidle/state*/disable; do
          local k; k="$(basename "$(dirname "$f")")"; k="${k#state}"
          (( k > cstates_max )) && { put "$f" 1 || rc=1; }
        done
      fi
    fi
  fi
  if [[ -n "$numa" ]]; then
    echo "kernel:"
    set_numa "$numa" || rc=1
  fi
  echo "GPU $gpu:"
  if [[ "$backend" == sysfs ]]; then
    run nvidia-smi -i "$gpu" -pm 1 || rc=1
    [[ -n "$gpu_clock" ]] && { run nvidia-smi -i "$gpu" -lgc "$gpu_clock,$gpu_clock" || rc=1; }
    [[ -n "$gpu_mem_clock" ]] && { run nvidia-smi -i "$gpu" -lmc "$gpu_mem_clock,$gpu_mem_clock" || rc=1; }
    [[ -n "$power" ]] && { run nvidia-smi -i "$gpu" -pl "$power" || rc=1; }
    (( exclusive )) && { run nvidia-smi -i "$gpu" -c EXCLUSIVE_PROCESS || rc=1; }
  else
    if [[ -n "$gpu_clock" ]]; then
      need_slurm_job && { run gpu_control ${gpu_mem_clock:+"$gpu_mem_clock"} "$gpu_clock" || rc=1; } || rc=1
    fi
    [[ -n "$power" ]] && { need_slurm_job && { run gpu_powerlimit "$power" "$gpu" || rc=1; } || rc=1; }
    (( exclusive )) && { unsupported "--gpu-exclusive" || rc=1; }
    [[ -z "$gpu_clock$power" ]] && echo "  nada a aplicar (persistence mode: ligado por gpu_control/gpu_powerlimit)"
  fi
  (( rc )) && echo "atenção: algum controle não foi aplicado (ver acima); o runner registra o estado real" >&2
  [[ -n "$gpu_clock" ]] && echo "confirme a trava sob carga: clock SM = $gpu_clock MHz na região medida (interference_check.py)"
  return $rc
}

restore() {
  [[ -r "$state" ]] || { echo "restore exige --state ARQUIVO existente" >&2; exit 2; }
  local -A s=()
  local k v
  while IFS='=' read -r k v; do [[ -z "$k" || "$k" == \#* ]] || s["$k"]="$v"; done <"$state"
  backend="${s[backend]:-sysfs}"
  gpu="${s[gpu]:-0}"
  if (( ! dry )) && [[ "$backend" == sysfs && "$(id -u)" != 0 ]]; then
    echo "restore com o backend sysfs exige root: sudo $0 restore --state $state" >&2; exit 1
  fi
  local rc=0 d p
  echo "GPU $gpu:"
  if [[ "$backend" == sysfs ]]; then
    case "${s[gpu.compute_mode]:-Default}" in
      Exclusive_Process) run nvidia-smi -i "$gpu" -c EXCLUSIVE_PROCESS || rc=1 ;;
      Prohibited) run nvidia-smi -i "$gpu" -c PROHIBITED || rc=1 ;;
      *) run nvidia-smi -i "$gpu" -c DEFAULT || rc=1 ;;
    esac
    [[ -n "${s[gpu.locked_clocks]:-}" ]] && { run nvidia-smi -i "$gpu" -rgc || rc=1; }
    [[ -n "${s[gpu.locked_mem_clocks]:-}" ]] && { run nvidia-smi -i "$gpu" -rmc || rc=1; }
    [[ -n "${s[gpu.power_limit_set]:-}" ]] && { run nvidia-smi -i "$gpu" -pl "${s[gpu.power_limit_w]}" || rc=1; }
    [[ "${s[gpu.persistence_mode]:-}" == Disabled ]] && { run nvidia-smi -i "$gpu" -pm 0 || rc=1; }
  else  # o epilog do job também desfaz clocks e potência
    [[ -n "${s[gpu.locked_clocks]:-}" ]] && { run gpu_control auto || rc=1; }
    [[ -n "${s[gpu.power_limit_set]:-}" ]] && { run gpu_powerlimit auto "$gpu" || rc=1; }
  fi
  echo "CPU:"
  for d in $(policies); do
    p="$(basename "$d")"
    [[ -n "${s[$p.min]:-}" ]] || continue
    set_policy "$d" "${s[$p.governor]}" "${s[$p.min]}" "${s[$p.max]}" || rc=1
  done
  [[ -n "${s[boost_file]:-}" ]] && { put "${s[boost_file]}" "${s[boost_value]}" || rc=1; }
  if [[ "$backend" == sysfs ]]; then
    for k in "${!s[@]}"; do
      [[ "$k" == cstate:* ]] && { put "${k#cstate:}" "${s[$k]}" || rc=1; }
    done
  fi
  [[ -n "${s[numa_balancing]:-}" ]] && { set_numa "${s[numa_balancing]}" || rc=1; }
  (( ! dry && ! rc )) && mv "$state" "$state.restored" && echo "estado restaurado; $state renomeado para $state.restored"
  return $rc
}

case "$cmd" in
  status) status ;;
  clocks) clocks ;;
  apply) apply; rc=$?; (( dry )) || { echo "--- estado atual"; status; }; exit $rc ;;
  restore) restore ;;
  *) sed -n '2,33p' "$0"; exit 2 ;;
esac
