#!/usr/bin/env bash
# Sessão isolada de medição na máquina local (DEC-021): aplica os controles de hardware e de sistema, escolhe e
# verifica a trava de clock da GPU com a carga real, executa a campanha como o usuário que chamou o sudo (nenhum
# arquivo de root no repositório) e desfaz tudo ao terminar, também em erro ou interrupção.
#
# Só para máquina própria, com root (backend sysfs de hpc_controls.sh). No PCAD os mecanismos são outros (seção 6
# da página do cluster: cpufreq-set, arquivo de boost, sysctl de NUMA e, dentro do job, gpu_control e
# gpu_powerlimit; sem C-states, SMT, interrupções, cgroups nem modo exclusivo): lá a sessão é
# experiments/runner/slurm/campaign.sbatch com experiments/platforms/pcad-*.json. Este script recusa rodar onde
# gpu_control existir.
#
#   sudo environment/isolated_session.sh [opções]
#   environment/isolated_session.sh --dry-run [opções]     plano e verificações, sem alterar nada e sem root
#
# Isolamento (revertido ao final; nada persiste após reinicialização):
#   CPU    governor performance, boost desligado, frequência base fixa, estados ociosos de índice > 1 desligados
#          (hpc_controls.sh) e SMT desligado (--keep-smt mantém)
#   CPUs   as CPUs de medição da plataforma ("auto": com afinidade à GPU, em núcleos distintos, fora da CPU 0)
#          ficam só para a campanha: os demais processos (system.slice, user.slice, init.scope) e as interrupções
#          de hardware vão para as outras CPUs, com o irqbalance parado (--no-cpu-shield desliga)
#   GPU    persistence mode, modo EXCLUSIVE_PROCESS e trava dos clocks gráfico e de memória, escolhida pela sonda
#          (experiments/runner/clock_probe.py: o maior clock aceito abaixo do menor clock sustentado em todas as
#          estratégias dos maiores workloads) e verificada com a trava aplicada; se não se sustentar, tenta os
#          clocks seguintes
#          (--no-clock-lock: sem trava)
#   Vídeo  --stop-display: para só o gerenciador de vídeo (systemctl stop display-manager.service) e o reinicia
#          por último, e a GPU deixa de atender os monitores (interferência medida: 9-20% do tempo de kernels,
#          DEC-012). Não usa `systemctl isolate multi-user.target`, que também inicia os serviços inativos do
#          multi-user.target (runner de CI, anacron; DIFF-24). Encerra a sessão gráfica: rodar de um console de
#          texto (Ctrl+Alt+F3), nunca de um terminal gráfico nem do console que o gerenciador de vídeo ocupa ao
#          voltar (o tty1, no gdm: o systemd encerraria esse login, e a sessão junto)
#
# Uma sessão por vez (trava em /run/lock). Recusa começar se uma sessão anterior deixou estado sem restaurar.
#
# Ordem: isolamento da CPU; build e suíte de testes (antes do modo exclusivo, que o compute-sanitizer pode não
# suportar); modo exclusivo; sonda e trava de clock; e, por experiments/runner/slurm/campaign.sbatch (o mesmo
# fluxo do PCAD), diagnóstico de interferência, campanha (padrão: piloto, --select replicate=1; --full: o
# desenho inteiro) e limites de erro. Os passos sem root rodam como o usuário, num escopo do systemd com todas as
# CPUs. A plataforma da sessão exige os controles (política require), a trava (expect_sm_clock_mhz, o valor
# observado) e as CPUs de medição. Registro em data/raw/session_<host>_<UTC>Z/: session.json, session.log,
# estado antes e depois, sonda, verificação e plataforma.
#
# Opções:
#   --design CSV          desenho (padrão experiments/design/precision_study.csv)
#   --platform JSON       plataforma base (padrão experiments/platforms/default.json)
#   --select COL=VAL      repassado ao runner (repetível; padrão replicate=1)
#   --full                o desenho inteiro (sem --select)
#   --no-error-limits     sem error_limits.py ao final
#   --stop-display        para o ambiente gráfico durante a sessão (de um console de texto)
#   --keep-smt            não desliga o SMT
#   --no-cpu-shield       não reserva as CPUs de medição (processos e interrupções)
#   --no-clock-lock       sem trava de clock da GPU
#   --dry-run             só o plano e as verificações
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
design="experiments/design/precision_study.csv" platform="experiments/platforms/default.json"
selects=() full=0 limits=1 stop_display=0 keep_smt=0 shield=1 clock_lock=1 dry=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --design) design="$2"; shift 2 ;;
    --platform) platform="$2"; shift 2 ;;
    --select) selects+=(--select "$2"); shift 2 ;;
    --full) full=1; shift ;;
    --no-error-limits) limits=0; shift ;;
    --stop-display) stop_display=1; shift ;;
    --keep-smt) keep_smt=1; shift ;;
    --no-cpu-shield) shield=0; shift ;;
    --no-clock-lock) clock_lock=0; shift ;;
    --dry-run) dry=1; shift ;;
    -h|--help) awk 'NR > 1 && !/^#/ {exit} NR > 1' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done
(( full )) && selects=()
(( full )) || (( ${#selects[@]} )) || selects=(--select replicate=1)

die() { echo "ERRO: $*" >&2; exit 1; }
log() { echo "[$(date -u +%H:%M:%S)] $*"; }
yes_no() { if (( $1 )); then echo "$2"; else echo "$3"; fi; }
console_hint() { if [[ "$1" == tty[0-9]* ]]; then echo "$1 (Ctrl+Alt+F${1#tty})"; else echo "${1:-?}"; fi; }
user="${SUDO_USER:-$(id -un)}"
is_root=0; [[ "$(id -u)" == 0 ]] && is_root=1
if (( ! dry )); then
  (( is_root )) || die "exige root: sudo $0 $*"
  [[ -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]] || die "rode com sudo a partir do seu usuário (SUDO_USER)"
fi
cd "$repo" || die "repositório inacessível: $repo"
[[ -f "$design" && -f "$platform" ]] || die "desenho ou plataforma inexistente: $design, $platform"

user_run() {  # comando (argumentos) como o usuário, no diretório do repositório
  if (( is_root )); then runuser -u "$user" -- "$@" 9>&-; else "$@"; fi  # (9: trava da sessão, só do root)
}
in_scope() {  # comando longo como o usuário, em shell de login (PATH do Nix), num escopo com todas as CPUs
  if (( dry )); then echo "  [dry-run] (escopo do systemd, todas as CPUs, como $user) $1"; return 0; fi
  systemd-run --quiet --scope --slice=stencil.slice -p AllowedCPUs="$(cat /sys/devices/system/cpu/online)" \
    runuser -u "$user" -- bash -lc "cd $(printf %q "$repo") && $1" 9>&-
}
act() {  # ação com root, registrada; com --dry-run, só mostrada
  if (( dry )); then echo "  [dry-run] $*"; return 0; fi
  if "$@"; then log "  ok: $*"; else log "  FALHA: $*"; return 1; fi
}
put() {
  if (( dry )); then echo "  [dry-run] $2 > $1"; return 0; fi
  echo "$2" >"$1" 2>/dev/null
}
hpc() { act environment/hpc_controls.sh "$@" --backend sysfs; }

# ---------------- verificações (nada é alterado antes delas) ----------------
# Sessão de login (logind) de onde o comando veio, pelo cgroup do processo (session-N.scope): o sudo do Ubuntu não
# cria sessão nova, mas roda o comando num pseudoterminal próprio (use_pty), por isso `tty` não serve.
sid="$(sed -n 's#.*/session-\([0-9][0-9]*\)\.scope$#\1#p' /proc/self/cgroup | head -n 1)"
stype="" login_tty=""
if [[ -n "$sid" ]]; then
  stype="$(loginctl show-session "$sid" -p Type --value 2>/dev/null)"
  login_tty="$(loginctl show-session "$sid" -p TTY --value 2>/dev/null)"
fi
if (( is_root )); then
  # Uma sessão por vez: duas sessões simultâneas salvam como "estado original" o que a outra já alterou e
  # disputam o mesmo build (aconteceu em 08/11/2026, DIFF-24). A trava acaba com o processo.
  lockfile=/run/lock/stencil-isolated-session.lock
  exec 9<>"$lockfile" || die "não foi possível abrir a trava $lockfile"
  flock -n 9 || die "outra sessão isolada já está em andamento: $(cat "$lockfile" 2>/dev/null).
Não rode de novo: volte ao console dela e acompanhe por lá; ela restaura tudo ao terminar."
  echo "pid $$, início $(date -u +%H:%M:%S) UTC, console $(console_hint "$login_tty")" >"$lockfile"
  # Estado de uma sessão anterior que não foi restaurado (*.state sem .restored): restaurar antes, à mão.
  leftover="$(compgen -G '/var/tmp/stencil-session-*/*.state' || true)"
  [[ -z "$leftover" ]] || die "sessão anterior não restaurada: $leftover
restaure com sudo environment/hpc_controls.sh restore --state <arquivo> (ou reinicie a máquina) e remova a pasta"
fi
! command -v gpu_control >/dev/null 2>&1 || die "gpu_control encontrado: isto é um nó do PCAD, onde os controles são
os da seção 6 da página do cluster (sem root). Use experiments/runner/slurm/campaign.sbatch com
experiments/platforms/pcad-*.json (environment/README.md §4.4 e §4.5)."
changes="$(user_run git status --porcelain --untracked-files=all -- . ':(exclude)data' ':(exclude)results')"
[[ -z "$changes" ]] || die "árvore com alterações não registradas (a campanha exige árvore limpa):
$changes"
apps="$(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader 2>/dev/null)"
[[ -z "$apps" ]] || die "outros processos de computação na GPU: $apps"
if (( is_root )); then runuser -u "$user" -- bash -lc 'command -v nix' >/dev/null; else bash -lc 'command -v nix' >/dev/null; fi \
  || die "nix não encontrado no shell de login de $user"
if (( stop_display && ! dry )); then
  [[ "$stype" == tty ]] || die "--stop-display encerra a sessão gráfica: rode de um console de texto
(Ctrl+Alt+F3, login, cd no repositório, sudo $0 ...); sessão atual: ${sid:-nenhuma}, tipo ${stype:-gráfica ou desconhecido}"
  # Ao voltar, o gerenciador de vídeo toma o console que declara em Conflicts= (getty@tty1, no gdm) e o systemd
  # encerra o login que estiver nele: foi o que derrubou a 2ª sessão de 08/11/2026 (DIFF-24).
  if systemctl show -p Conflicts --value display-manager.service 2>/dev/null | tr ' ' '\n' \
       | grep -qxE "(getty|autovt)@${login_tty}\.service"; then
    die "o console $login_tty é o que o gerenciador de vídeo ocupa ao voltar: no fim, o systemd encerraria este login e
a sessão junto. Rode de outro console (Ctrl+Alt+F3)"
  fi
  log "sessão de login $sid, tipo $stype, console $(console_hint "$login_tty"): o ambiente gráfico pode ser parado"
fi
gpu="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("device", 0))' "$platform")"

stamp="$(date -u +%Y%m%dT%H%M%S)"
session="data/raw/session_$(hostname)_${stamp}Z"
state="/var/tmp/stencil-session-$stamp"
log "sessão isolada$(yes_no "$dry" " (dry-run)" "") em $(hostname), usuário $user, GPU $gpu; registro em $session"
log "desenho $design, plataforma base $platform, seleção: ${selects[*]:-desenho inteiro}"
before_dirs="$(ls -1 data/raw 2>/dev/null)"
if (( ! dry )); then
  user_run mkdir -p "$session" && user_run touch "$session/session.log" || die "não foi possível criar $session"
  mkdir -p "$state" && chmod 700 "$state"
  # O tee ignora HUP, INT e TERM: o registro segue até o fim da restauração mesmo se o console cair (DIFF-24).
  exec > >(trap '' HUP INT TERM; exec tee -a "$repo/$session/session.log") 2>&1
  environment/hpc_controls.sh status --gpu "$gpu" >"$state/controls_before.txt"
fi

# ---------------- restauração (sempre, em ordem inversa) ----------------
restored=0 irq_backup="$state/irq_affinity.txt" smt_before="" irqbalance_was=0 shielded=() display_stopped=0
restore() {
  (( restored )) && return
  restored=1
  (( dry )) && return
  log "restaurando o estado anterior"
  [[ -f "$state/clock.state" ]] && environment/hpc_controls.sh restore --state "$state/clock.state"
  [[ -f "$state/gpu.state" ]] && environment/hpc_controls.sh restore --state "$state/gpu.state"
  # (restore lê o backend do arquivo de estado: sysfs)
  [[ -n "$smt_before" ]] && put /sys/devices/system/cpu/smt/control "$smt_before" && log "  SMT: $smt_before"
  [[ -f "$state/base.state" ]] && environment/hpc_controls.sh restore --state "$state/base.state"
  if [[ -f "$irq_backup" ]]; then
    while read -r f v; do echo "$v" >"$f" 2>/dev/null; done <"$irq_backup"
    log "  afinidade das interrupções restaurada"
  fi
  for s in "${shielded[@]}"; do systemctl set-property --runtime "$s" AllowedCPUs= && log "  $s: todas as CPUs"; done
  (( irqbalance_was )) && systemctl start irqbalance && log "  irqbalance reiniciado"
  environment/hpc_controls.sh status --gpu "$gpu" >"$state/controls_after.txt"
  cp "$state"/controls_*.txt "$state"/*.state* "$state"/irq_affinity.txt "$repo/$session/" 2>/dev/null
  chown -R "$user": "$repo/$session"
  log "estado restaurado (antes e depois: $session/controls_before.txt e controls_after.txt)"
  # Um *.state sem .restored indica restauração que falhou: a pasta fica, para restaurar à mão.
  if compgen -G "$state/*.state" >/dev/null; then
    log "ATENÇÃO: restauração incompleta; estados em $state (sudo environment/hpc_controls.sh restore --state ...)"
  else
    rm -rf "$state"
  fi
  # Por último, com o registro completo: ao voltar, o gerenciador de vídeo encerra o login do console que ocupa.
  if (( display_stopped )); then
    systemctl start display-manager.service && log "ambiente gráfico restaurado"
  fi
}
trap restore EXIT
trap 'log "interrompido"; exit 130' INT TERM
trap 'log "interrompido: o console desta sessão foi encerrado (SIGHUP)"; exit 129' HUP

# ---------------- isolamento da CPU e do sistema ----------------
if (( shield && ! dry )); then  # afinidades originais, antes de qualquer mudança (o SMT desligado as altera)
  for f in /proc/irq/[0-9]*/smp_affinity_list; do [[ -r "$f" ]] && echo "$f $(cat "$f")"; done >"$irq_backup"
  echo "/proc/irq/default_smp_affinity $(cat /proc/irq/default_smp_affinity)" >>"$irq_backup"
fi
if (( stop_display )); then
  if systemctl is-active --quiet display-manager.service; then
    log "ambiente gráfico: parando $(systemctl show -p Id --value display-manager.service) (só ele; nenhum outro serviço)"
    log "  se a tela trocar de console, volte ao $(console_hint "$login_tty") e NÃO rode o comando de novo"
    display_stopped=1  # religado no fim mesmo se a parada falhar no meio (start não muda um serviço ativo)
    act systemctl stop display-manager.service
    for _ in $(seq 30); do
      (( dry )) && break
      [[ "$(nvidia-smi -q 2>/dev/null | grep -c -E 'Type +: +G')" == 0 ]] && break
      sleep 1
    done
    # Ao parar, o gerenciador de vídeo pode ativar outro console (em 08/11/2026, o usuário viu uma tela de login no
    # tty1 e rodou ali uma 2ª sessão, DIFF-24): volta ao console desta sessão.
    if [[ "$login_tty" == tty[0-9]* ]]; then act chvt "${login_tty#tty}"; fi
  else
    log "ambiente gráfico: o gerenciador de vídeo já está parado (nada a restaurar)"
  fi
fi
if systemctl is-active --quiet irqbalance; then
  log "irqbalance: parando (as interrupções ficam onde forem colocadas)"
  act systemctl stop irqbalance && irqbalance_was=1
fi
log "CPU: governor performance, boost desligado, frequência base fixa, estados ociosos > 1 desligados"
hpc apply --state "$state/base.state" --gpu "$gpu" --cpu-freq base --cstates-max 1
if (( ! keep_smt )) && [[ "$(cat /sys/devices/system/cpu/smt/control 2>/dev/null)" == on ]]; then
  log "SMT: desligando"
  put /sys/devices/system/cpu/smt/control off && smt_before=on
fi
cpus="$(user_run python3 experiments/runner/common.py resolve-cpus "$platform")"
others="$( [[ -n "$cpus" ]] && python3 experiments/runner/common.py complement "$cpus")"
if (( shield )) && [[ -n "$cpus" && -n "$others" ]]; then
  log "CPUs de medição: $cpus; demais processos e interrupções: $others"
  for s in system.slice user.slice init.scope; do
    act systemctl set-property --runtime "$s" AllowedCPUs="$others" && shielded+=("$s")
  done
  moved=0 refused=0
  for f in /proc/irq/[0-9]*/smp_affinity_list; do
    [[ -r "$f" ]] || continue
    if put "$f" "$others"; then moved=$((moved + 1)); else refused=$((refused + 1)); fi
  done
  put /proc/irq/default_smp_affinity "$(python3 -c 'import sys; print(format(sum(1 << int(c) for c in sys.argv[1].split(",")), "x"))' "$others")"
  log "interrupções: $moved movidas para as CPUs $others, $refused recusadas pelo kernel (fixas por CPU)"
elif [[ -z "$cpus" ]]; then
  log "a plataforma não fixa CPUs de medição: sem reserva de CPUs"
fi

# ---------------- build e testes (GPU ainda em modo compartilhado) ----------------
log "build e suíte de testes no shell .#node do flake"
if (( dry )); then
  build="build/<arch>-sm<cc>-nix"
  in_scope "nix develop .#node --command bash -c 'environment/build.sh && cd <build> && ctest --output-on-failure'"
else
  build="$(in_scope "nix develop .#node --command bash -c 'environment/build.sh | tail -n 1'" | tail -n 1)"
  [[ -d "$build" ]] || die "build falhou"
  in_scope "nix develop .#node --command bash -c 'cd $build && ctest --output-on-failure'" || die "suíte de testes falhou"
fi

# ---------------- GPU: modo exclusivo e trava de clock ----------------
log "GPU: persistence mode e modo EXCLUSIVE_PROCESS"
hpc apply --state "$state/gpu.state" --no-cpu --gpu "$gpu" --gpu-exclusive

make_platform() {  # plataforma da sessão: controles exigidos, CPUs de medição e trava observada (ou null)
  user_run python3 - "$platform" "$session/platform.json" "$cpus" "$1" "$keep_smt" "$stop_display" <<'PY'
import json, sys
base, out, cpus, lock, keep_smt, stop_display = sys.argv[1:]
p = json.load(open(base))
p["_doc_session"] = "Gerada por environment/isolated_session.sh: controles aplicados pela sessão e exigidos aqui."
c = p.setdefault("controls", {})
c.update(policy="require", apply=[])
expect = {"cpu.governor": "performance", "cpu.boost": "0", "gpu.persistence_mode": "Enabled",
          "gpu.compute_mode": "Exclusive_Process"}
if keep_smt == "0":
    expect["cpu.smt"] = "off"
if stop_display == "1":
    expect["gpu.graphics_procs"] = "0"
c["expect"] = expect
c["expect_sm_clock_mhz"] = int(lock) if lock else None
if cpus:
    p["cpu_affinity"] = [int(x) for x in cpus.split(",")]
p["require_clean_git"] = True
json.dump(p, open(out, "w"), indent=2, ensure_ascii=False)
PY
}
probe() {  # sonda de clock (sem trava, ou verificação com --expect-clock)
  in_scope "nix develop .#node --command python3 experiments/runner/clock_probe.py --build-dir $build \
    --platform $session/platform.json --output-root $session $*"
}
json_get() { python3 -c 'import json, sys; v = json.load(open(sys.argv[1])).get(sys.argv[2]); print("" if v is None else (",".join(map(str, v)) if isinstance(v, list) else v))' "$1" "$2"; }

observed="" lock_note="sem trava (--no-clock-lock)"
(( dry )) || make_platform ""
if (( clock_lock )); then
  lock_note="a sonda não produziu resultado (ver $session/clock_probe): sem trava"
  log "sonda de clock sem trava: todas as estratégias dos maiores workloads (HotSpot3D com 4x os passos)"
  probe --campaign-id clock_probe
  if (( ! dry )) && [[ -f "$session/clock_probe/result.json" ]]; then
    suggested="$(json_get "$session/clock_probe/result.json" lock_mhz)"
    mem="$(json_get "$session/clock_probe/result.json" memory_clock_mhz)"
    next="$(json_get "$session/clock_probe/result.json" next_lower_mhz)"
    lock_note="a sonda não sugeriu clock (ver $session/clock_probe)"
    n=0
    for candidate in $suggested $(echo "$next" | tr ',' ' ' | cut -d' ' -f1-2); do
      n=$((n + 1))
      log "trava de clock, tentativa $n: gráfico $candidate MHz, memória $mem MHz"
      if ! hpc apply --state "$state/clock.state" --no-cpu --gpu "$gpu" --gpu-clock-mhz "$candidate" \
           --gpu-mem-clock-mhz "$mem"; then
        log "  trava de memória sem suporte ou recusada: só a gráfica"
        [[ -f "$state/clock.state" ]] && environment/hpc_controls.sh restore --state "$state/clock.state" \
          && mv "$state/clock.state.restored" "$state/clock.state.memfail$n"
        hpc apply --state "$state/clock.state" --no-cpu --gpu "$gpu" --gpu-clock-mhz "$candidate" || {
          [[ -f "$state/clock.state" ]] && environment/hpc_controls.sh restore --state "$state/clock.state" \
            && mv "$state/clock.state.restored" "$state/clock.state.fail$n"
          continue; }
      fi
      if probe --campaign-id "clock_verify_$n" --expect-clock "$candidate" --repetitions 1; then
        observed="$(json_get "$session/clock_verify_$n/result.json" observed_mhz)"
        lock_note="trava de $candidate MHz verificada na tentativa $n ($observed MHz constantes sob carga)"
        break
      fi
      environment/hpc_controls.sh restore --state "$state/clock.state" \
        && mv "$state/clock.state.restored" "$state/clock.state.attempt$n"
    done
  fi
  log "clock da GPU: $lock_note"
fi
(( dry )) || make_platform "$observed"

# ---------------- campanha ----------------
log "campanha: diagnóstico, ${selects[*]:-desenho inteiro}$(yes_no "$limits" ", limites de erro" "")"
in_scope "STENCIL_ERROR_LIMITS=$limits STENCIL_SKIP_TESTS=1 bash experiments/runner/slurm/campaign.sbatch \
  $(printf %q "$design") $session/platform.json ${selects[*]}"
campaign_rc=$?
log "campanha: código $campaign_rc"

if (( ! dry )); then
  created="$(comm -13 <(echo "$before_dirs" | sort) <(ls -1 data/raw | sort) | grep -v "^session_" | paste -sd, -)"
  user_run python3 - "$session/session.json" <<PY
import json, sys
json.dump({"host": "$(hostname)", "user": "$user", "started_utc": "$stamp", "ended_utc": "$(date -u +%Y%m%dT%H%M%S)",
           "design": "$design", "base_platform": "$platform", "selection": "${selects[*]}",
           "display_stopped": bool($display_stopped), "smt_disabled": "$smt_before" == "on",
           "irqbalance_stopped": bool($irqbalance_was), "measured_cpus": "$cpus", "other_cpus": "$others",
           "shielded_units": "${shielded[*]}".split(), "gpu_clock_lock_mhz": int("$observed") if "$observed" else None,
           "gpu_clock_note": "$lock_note", "campaign_exit_code": $campaign_rc,
           "created_dirs": [d for d in "$created".split(",") if d]}, open(sys.argv[1], "w"), indent=2, ensure_ascii=False)
PY
fi
exit "$campaign_rc"
