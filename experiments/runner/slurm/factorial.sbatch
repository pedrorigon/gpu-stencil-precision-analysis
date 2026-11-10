#!/usr/bin/env bash
#SBATCH --job-name=stencil-factorial
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --time=24:00:00
#SBATCH --signal=B:USR1@1500
#SBATCH --output=stencil-factorial-%j.out
#SBATCH --propagate=NONE
# Experimento fatorial completo, de ponta a ponta, com um único comando (docs/06, DEC-031). Da raiz do repositório no PCAD:
#
#   sbatch -p <partição> -w <nó> experiments/runner/slurm/factorial.sbatch
# Conjunto full: 15 réplicas de 1.408 tratamentos = 21.120 execuções de desempenho por nó, CUDA Graphs desligado (DEC-038).
#
# Para repetir o teste curto da automação: STENCIL_SET=smoke sbatch -p <partição> -w <nó> --time=01:00:00 <este arquivo>.
# Num nó já alocado por salloc (a partição é exclusiva: um sbatch para o mesmo nó esperaria o fim do salloc), no nó, num tmux,
# da raiz do repositório: export SLURM_JOB_ID=<job do salloc>; bash <este arquivo>   (environment/README.md §4.6).
#
# Etapas: (1) confere nó, GPU, disco e imagem antes de alterar qualquer coisa, inclusive pela verificação prévia
# (experiments/runner/preflight.py; DEC-033); (2) cria uma cópia de trabalho no disco local do nó, no commit desta execução;
# (3) por environment/pcad_session.sh: controles de CPU e GPU, build, suíte de testes e trava de clock verificada em cada
# execução; (4) acurácia: no desenho unificado (DEC-038), as fases de evidência de run_experiment.py, na própria campanha
# (referências FP64, validação com diagnósticos e amostras do campo, perfis do Nsight Compute, controles de passo de tempo e
# de passos fixos); nos desenhos antigos, accuracy_stage.py antes dela (DEC-039); (5) campanha de desempenho em blocos por
# réplica; (6) restaura os controles, e os dados em texto vão para a área do usuário somente na cópia final.
#
# Versão do código (decisão do usuário, DEC-033): cada execução usa a mais recente, o commit atual da cópia do repositório no
# PCAD (git pull antes de rodar; só o que tem commit entra). Cada commit tem cópia de trabalho, pasta de cópias e campanha
# próprias, e uma execução de outro commit fica preservada. Retomada: o mesmo comando, no mesmo nó e no mesmo commit, continua
# de onde parou, sem repetir linhas, e refaz as que falharam (com as falhas registradas); depois de um git pull, é uma execução
# nova, e STENCIL_COMMIT=<commit> continua a anterior. Exige os binários da primeira sessão no disco local do nó: se ele tiver
# sido limpo, os dados em texto voltam da área de cópia, mas a recompilação não é idêntica byte a byte, e o executor recusa
# continuar, sem alterar nada (DEC-031).
# Outros nós (DEC-033): a plataforma vem da partição (grace: pcad-grace-factorial.json; as demais: pcad-tupi-factorial.json), e os
# valores de site.* que dependem do nó (trava, CPUs de fundo, imagem por arquitetura) são resolvidos para ele (common.py site).
# A trava é comum ao mesmo modelo de GPU (hardware comum): aplicada direto onde já se sustentou e verificada sob carga nas
# outras placas do modelo antes de medir; um modelo sem trava (a L40S da grace) roda a sonda, que escolhe o maior clock
# aceito e estável. O nó é fator da análise: compare nós que rodaram o mesmo commit.
# Tempo: 25 min antes do limite do job, a parada entre duas linhas é pedida pelo aviso USR1 do Slurm (só em sbatch) e por
# stop_at_deadline.sh, que relê o fim do job a cada 2 min (qualquer forma de execução). Nada é interrompido no meio.
#
# Cópia para o /home (DEC-033; copy_raw.sh): só no fim, nunca durante a execução, para nenhuma E/S a mais disputar a máquina
# com as medições (decisão do usuário). Vai num arquivo tar único, <área de cópia>/raw.tar (DEC-039): no /home, cada arquivo
# criado custa uma gravação síncrona no disco do frontend. Ela só começa com pelo menos STENCIL_FINAL_COPY_MIN_S (900) s de
# job pela frente, espera a gravação de verdade (sync) no /home (NFS) e no scratch, confere o SHA-256 relido pelo cliente
# NFS e deixa o resultado em <área de cópia>/COPIA_FINAL.txt. Estados de campo acima de 256 MiB ficam no disco do nó, listados
# em LEFT_ON_NODE.sha256 (decisão do usuário; copy_raw.sh). Se o Slurm estiver encerrando o job (TERM), nenhuma cópia começa: o job não pode terminar
# com E/S em andamento, que deixa processos presos e tira o nó de serviço ("Kill task failed"). Nesse caso, os dados ficam
# só no scratch do nó, e STENCIL_COPY_ONLY=1 (com STENCIL_COMMIT do commit da execução) só copia, numa próxima alocação dele.
#
# Variáveis opcionais: STENCIL_SET (full ou smoke), STENCIL_COMMIT (padrão: o atual), STENCIL_PLATFORM, STENCIL_WORK (padrão
# <scratch>/stencil-factorial-<conjunto>-<commit>), STENCIL_BACKUP (padrão ~/stencil-factorial-<conjunto>/<commit>/<nó>),
# STENCIL_CLOCK_MHZ (0 roda a sonda), STENCIL_STOP_MARGIN_S (1500), STENCIL_FINAL_COPY_MIN_S (900: tempo mínimo de job para a
# cópia final), STENCIL_COPY_ONLY=1 (só a cópia final dos dados que ficaram neste nó), STENCIL_DRY_RUN=1 (só mostra os valores
# resolvidos e a verificação prévia; nada é alterado), STENCIL_SKIP_PREFLIGHT=1. <commit> = os 7 primeiros caracteres.
# Situação da campanha: <área de cópia>/STATUS.txt, no início e no fim; durante, no nó (tmux, runs.csv no scratch).
set -uo pipefail
# A submissão pelo frontend traz o PATH dele, onde gcc e nvcc são outros programas: as ferramentas do nó vêm primeiro.
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH"

log() { echo "[$(date '+%F %T')] $*"; }
die() { log "ERRO: $*"; exit 1; }

SRC="${SLURM_SUBMIT_DIR:-$PWD}"
SET="${STENCIL_SET:-full}"
case "$SET" in
  full) DESIGN=experiments/design/precision_factorial.csv ;;
  smoke) DESIGN=experiments/design/precision_factorial_smoke.csv ;;
  *) die "STENCIL_SET deve ser full ou smoke: $SET" ;;
esac

# ---------------- (1) verificações: nada foi alterado até aqui ----------------
[[ -n "${SLURM_JOB_ID:-}" ]] || die "fora de um job do Slurm (num nó alocado por salloc: export SLURM_JOB_ID=<job>)"
git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1 || die "submeta da raiz do repositório: $SRC não é um repositório Git"
# O commit desta execução: o atual (a versão mais recente) ou o de STENCIL_COMMIT (continuar uma execução anterior).
RUN_COMMIT="$(git -C "$SRC" rev-parse --verify --quiet "${STENCIL_COMMIT:-HEAD}^{commit}")" \
  || die "commit ${STENCIL_COMMIT:-HEAD} inexistente em $SRC"
C7="${RUN_COMMIT:0:7}"
NODE="$(hostname -s)"
ARCH="$(uname -m)"
export SLURM_JOB_PARTITION="${SLURM_JOB_PARTITION:-$(squeue -h -j "$SLURM_JOB_ID" -o %P 2>/dev/null)}"
# A plataforma vem da partição (DEC-033); STENCIL_PLATFORM escolhe outra.
case "$SLURM_JOB_PARTITION" in
  grace) PLATFORM="${STENCIL_PLATFORM:-experiments/platforms/pcad-grace-factorial.json}" ;;
  *) PLATFORM="${STENCIL_PLATFORM:-experiments/platforms/pcad-tupi-factorial.json}" ;;
esac
[[ -f "$SRC/$PLATFORM" && -f "$SRC/$DESIGN" ]] || die "plataforma ou desenho inexistente em $SRC: $PLATFORM, $DESIGN"
# Executor do desenho (DEC-039): run_experiment.py no unificado (DEC-038), com a acurácia dentro da campanha. É conferido
# de novo na cópia de trabalho, que pode ser de outro commit (STENCIL_COMMIT).
RUNNER="$(python3 "$SRC/experiments/runner/common.py" design-runner "$SRC/$DESIGN")" || die "executor do desenho indefinido"
RUNNER="${RUNNER##*/}"
DEVICE="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("device", 0))' "$SRC/$PLATFORM")"
GPU_MODEL="$(nvidia-smi -i "$DEVICE" --query-gpu=name --format=csv,noheader 2>/dev/null | head -n 1)"
site() {  # site.<chave> para este nó (escalar, ou mapa por nó, modelo de GPU e arquitetura), com variáveis e ~ expandidas
  python3 "$SRC/experiments/runner/common.py" site "$SRC/$PLATFORM" "$1" --node "$NODE" --arch "$ARCH" --gpu "$GPU_MODEL"
}
SCRATCH="$(site scratch)"
CONTAINER="${STENCIL_CONTAINER:-$(site container)}"
ARCHIVE="${STENCIL_IMAGE_ARCHIVE:-$(site image_archive)}"
# Trava da GPU (DEC-033), comum para o mesmo modelo de GPU: "fixed" = aplicada direto (já sustentada neste nó, ou dada
# em STENCIL_CLOCK_MHZ); "verify" = a do modelo, verificada sob carga nesta placa antes de medir; "probe" = a sonda
# escolhe o maior clock aceito e estável nesta GPU (modelo sem trava, ou STENCIL_CLOCK_MHZ=0).
read -r LOCK_MODE LOCK < <(python3 "$SRC/experiments/runner/common.py" lock-plan "$SRC/$PLATFORM" --node "$NODE" \
                             --arch "$ARCH" --gpu "$GPU_MODEL")
[[ -n "${LOCK_MODE:-}" ]] || die "trava da GPU indefinida (STENCIL_CLOCK_MHZ=${STENCIL_CLOCK_MHZ:-} inválido?)"
LOCK="${LOCK:-}"
BG_CPUS="$(site background_cpus)"
MIN_FREE_GIB="$(site min_free_gib)"
MIN_FREE_GIB="${MIN_FREE_GIB:-150}"
[[ -n "$SCRATCH" ]] || die "a plataforma $PLATFORM não define site.scratch para $NODE"
WORK="${STENCIL_WORK:-$SCRATCH/stencil-factorial-$SET-$C7}"
# Uma pasta de cópias por commit e por nó: a campanha (com a acurácia, no desenho unificado), o commit e a situação de
# uma execução não se misturam com os de outro nó nem com os de outra versão do código (DEC-033).
BACKUP="${STENCIL_BACKUP:-$HOME/stencil-factorial-$SET/$C7/$NODE}"
CAMPAIGN="factorial_${SET}_${NODE}_$C7"
STOP=data/STOP
export STENCIL_CONTAINER="$CONTAINER" STENCIL_IMAGE_ARCHIVE="$ARCHIVE"
# Num job em lote pode não haver sessão de login: o Podman sem root precisa do diretório do usuário.
uid="$(id -u)"
if [[ -d "/run/user/$uid" && -w "/run/user/$uid" ]]; then
  export XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus"
fi

case "$LOCK_MODE" in
  fixed) lock_note="$LOCK MHz, aplicada direto (já sustentada neste nó)"
         [[ -n "${STENCIL_CLOCK_MHZ:-}" ]] && lock_note="$LOCK MHz, aplicada direto (dada em STENCIL_CLOCK_MHZ)" ;;
  verify) lock_note="$LOCK MHz, comum ao modelo ${GPU_MODEL:-?}, verificada sob carga nesta placa antes de medir" ;;
  *) lock_note="pela sonda (maior clock aceito e estável nesta GPU)" ;;
esac
log "job $SLURM_JOB_ID em $NODE ($ARCH, ${GPU_MODEL:-GPU não identificada}, partição ${SLURM_JOB_PARTITION:-?}); conjunto $SET; plataforma $PLATFORM; executor $RUNNER"
log "commit $C7${STENCIL_COMMIT:+ (STENCIL_COMMIT)}; trabalho $WORK; cópias em $BACKUP; trava $lock_note; CPUs de fundo ${BG_CPUS:-nenhuma}"
preflight=(python3 "$SRC/experiments/runner/preflight.py" --src "$SRC" --platform "$PLATFORM" --set "$SET" --node "$NODE"
           --commit "$RUN_COMMIT" --gpu-model "$GPU_MODEL" --scratch "$SCRATCH" --container "$CONTAINER" --archive "$ARCHIVE"
           --lock "$LOCK" --lock-mode "$LOCK_MODE" --background "$BG_CPUS" --min-free-gib "$MIN_FREE_GIB" --work "$WORK"
           --backup "$BACKUP")
if [[ -n "${STENCIL_DRY_RUN:-}" ]]; then
  "${preflight[@]}"
  exit $?
fi
if [[ -n "${STENCIL_COPY_ONLY:-}" ]]; then
  # Só a cópia final de uma execução que ficou no disco do nó (job encerrado antes da cópia): nem GPU nem medição.
  [[ -d "$WORK/data/raw" ]] || die "nada a copiar: $WORK/data/raw não existe neste nó"
  mkdir -p "$BACKUP" || die "não foi possível criar $BACKUP"
else
  command -v gpu_control >/dev/null 2>&1 || die "gpu_control ausente: este nó não tem os controles do PCAD"
  command -v podman >/dev/null 2>&1 || die "podman ausente"
  nvidia-smi -L >/dev/null 2>&1 || die "nvidia-smi falhou: GPU indisponível"
  apps="$(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader 2>/dev/null)"
  [[ -z "$apps" ]] || die "outros processos na GPU: $apps"
  mkdir -p "$SCRATCH" "$BACKUP" || die "não foi possível criar $SCRATCH ou $BACKUP"
  free_gib="$(df -BG --output=avail "$SCRATCH" | tail -1 | tr -dc 0-9)"
  (( free_gib >= MIN_FREE_GIB )) || die "disco local com $free_gib GiB livres; o mínimo é $MIN_FREE_GIB GiB"
  image="${CONTAINER#podman:}"
  if ! podman image exists "$image"; then [[ -f "$ARCHIVE" ]] || die "imagem $image ausente no nó e arquivo $ARCHIVE inexistente"; fi
  podman info >/dev/null 2>&1 || die "podman info falhou (XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-}); ver loginctl enable-linger"
  if [[ -z "${STENCIL_SKIP_PREFLIGHT:-}" ]]; then
    report="$BACKUP/preflight_${NODE}_$SLURM_JOB_ID.txt"
    "${preflight[@]}" --report "$report" || die "verificação prévia com bloqueio (acima e em $report): nada foi alterado"
  fi
fi

# ---------------- (2) cópia de trabalho, no commit desta execução ----------------
head_commit="$(git -C "$SRC" rev-parse HEAD)" || die "commit atual indisponível"
if [[ ! -d "$WORK/.git" ]]; then
  # A campanha fica presa a esse commit: uma retomada precisa dos mesmos binários.
  git clone -q "$SRC" "$WORK" || die "clone falhou"
  git -C "$WORK" checkout -q --detach "$RUN_COMMIT" || die "checkout de $RUN_COMMIT falhou"
fi
work_commit="$(git -C "$WORK" rev-parse HEAD)"
[[ "$work_commit" == "$RUN_COMMIT" ]] \
  || die "a cópia de trabalho $WORK está no commit $work_commit, e esta execução é do $RUN_COMMIT: use outro STENCIL_WORK"
echo "$work_commit" >"$BACKUP/COMMIT"
[[ "$work_commit" == "$head_commit" ]] \
  || log "aviso: execução do commit $work_commit (STENCIL_COMMIT); o repositório está em $head_commit"
rodinia=third_party/rodinia_3.1/data/hotspot3D
if [[ -z "${STENCIL_COPY_ONLY:-}" && -d "$SRC/$rodinia" ]]; then
  rsync -a "$SRC/$rodinia/" "$WORK/$rodinia/" || die "cópia dos dados do Rodinia falhou"
fi
cd "$WORK" || die "$WORK inacessível"
# O executor do commit desta execução; um commit anterior ao DEC-039 só tinha run_campaign.py.
RUNNER="$(python3 experiments/runner/common.py design-runner "$DESIGN" 2>/dev/null)" || RUNNER=run_campaign.py
RUNNER="${RUNNER##*/}"
mkdir -p data/raw
if [[ -z "${STENCIL_COPY_ONLY:-}" ]]; then
  rm -f "$STOP"
  if [[ ! -d "data/raw/$CAMPAIGN" && -f "$BACKUP/raw.tar" ]] && tar -tf "$BACKUP/raw.tar" "./$CAMPAIGN/runs.csv" >/dev/null 2>&1; then
    log "disco local sem a campanha: restaurando os dados em texto de $BACKUP/raw.tar"
    (cd "$BACKUP" && sha256sum --quiet -c raw.tar.sha256) || die "$BACKUP/raw.tar não confere com raw.tar.sha256"
    tar -xf "$BACKUP/raw.tar" -C data/raw || die "restauração falhou"
  elif [[ ! -d "data/raw/$CAMPAIGN" && -f "$BACKUP/raw/$CAMPAIGN/runs.csv" ]]; then  # cópia arquivo por arquivo (antes do DEC-039)
    log "disco local sem a campanha: restaurando os dados em texto de $BACKUP/raw"
    rsync -a "$BACKUP/raw/" data/raw/ || die "restauração falhou"
  fi
fi
export SLURM_SUBMIT_DIR="$WORK"   # campaign.sbatch trabalha a partir daqui
resume=0
[[ -d "data/raw/$CAMPAIGN" ]] && resume=1
(( resume )) && { export STENCIL_SKIP_DIAGNOSTIC=1; log "retomada da campanha $CAMPAIGN"; }

# ---------------- tarefas de fundo, situação e cópia final ----------------
# Durante a execução, nada é copiado para o /home: nenhuma E/S de rede ou de disco a mais disputa a máquina com as medições
# (decisão do usuário, DEC-033). Só o vigia do prazo roda em paralelo, nas CPUs de fundo: as da plataforma para este nó;
# "auto" = longe das CPUs de medição (common.py background-cpus).
if [[ "$BG_CPUS" == auto ]]; then BG_CPUS="$(python3 "$SRC/experiments/runner/common.py" background-cpus "$SRC/$PLATFORM")"; fi
low=(nice -n 19)
if [[ -n "$BG_CPUS" ]] && taskset -c "$BG_CPUS" true 2>/dev/null; then
  low=(taskset -c "$BG_CPUS" nice -n 19)
  log "tarefas de fundo (vigia do prazo, situação, cópia final) nas CPUs $BG_CPUS"
else
  log "aviso: tarefas de fundo sem CPUs fixas (${BG_CPUS:-nenhuma disponível}), só com nice 19"
fi
status() {
  "${low[@]}" python3 - "$DESIGN" "data/raw/$CAMPAIGN/runs.csv" "$SLURM_JOB_ID" "$work_commit" <<'PY' >"$BACKUP/STATUS.txt" 2>&1
import collections, csv, os, sys, time
design, runs, job, commit = sys.argv[1:]
d = list(csv.DictReader(open(design)))
r = list(csv.DictReader(open(runs))) if os.path.exists(runs) else []
last = {}
for x in r:
    last[x["run_order"]] = x
by = collections.Counter(x["status"] for x in last.values())
reps = collections.Counter(x["replicate"] for x in d)
finished = ("ok", "resource_unavailable", "domain_unsupported")  # resultados da linha, não falhas (DEC-028/038)
done = collections.Counter(x["replicate"] for x in last.values() if x["status"] in finished)
full = sum(done[k] == n for k, n in reps.items())
print(f"atualizado em {time.strftime('%F %T')}; job {job}; commit {commit}")
print(f"linhas: {len(last)} de {len(d)}; ok {by['ok']}; falhas {len(last) - sum(by[s] for s in finished)}")
print(f"réplicas completas: {full} de {len(reps)}; contaminadas {sum(x['contaminated'] == 'True' for x in r)}; clock fora da trava {sum(x.get('sm_clock_as_expected') == 'False' for x in r)}")
if r:
    print(f"última linha: {r[-1]['precision']} {r[-1]['workload_id']} réplica {r[-1]['replicate']}: {r[-1]['status']}")
for name in ("validation.csv", "profiles.csv"):  # fases de evidência do desenho unificado (DEC-038)
    path = os.path.join(os.path.dirname(runs), name)
    if os.path.exists(path):
        c = collections.Counter(x["status"] for x in csv.DictReader(open(path)))
        print(f"{name}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
PY
  [[ -f data/raw/accuracy_stage/report.csv ]] && { echo "acurácia:"; cat data/raw/accuracy_stage/report.csv; } >>"$BACKUP/STATUS.txt"
}
copy_raw() { "${low[@]}" bash "$SRC/experiments/runner/slurm/copy_raw.sh" "$@"; }
pending_kb() { awk '/^(Dirty|Writeback):/ {s += $2} END {print s + 0}' /proc/meminfo; }
final_copy() {  # a única cópia para o /home (copy_raw.sh): com tempo de sobra, sync e conferência; código 1 se não ficou completa
  local skip latest rc t0=$SECONDS
  # Só começa com tempo de sobra: o job não pode terminar com E/S em andamento no /home, que deixa processos presos e
  # tira o nó de serviço ("Kill task failed"; DEC-033).
  skip="$(copy_raw can-copy "$SLURM_JOB_ID" "${STENCIL_FINAL_COPY_MIN_S:-900}")"
  if [[ -n "$skip" ]]; then
    log "$skip: sem a cópia final; os dados estão só em $WORK, no disco deste nó" \
        "(para copiar depois, neste nó: STENCIL_COPY_ONLY=1 STENCIL_COMMIT=$work_commit)"
    return 1
  fi
  latest="$(ls -1dt data/raw/session_* 2>/dev/null | head -1)"
  [[ -f "$latest/session.log" ]] && cp -f "$latest/session.log" "$BACKUP/" 2>/dev/null
  status
  # tar único no scratch, cópia, sync no /home e no scratch, conferência pelo SHA-256 e o resultado em COPIA_FINAL.txt.
  copy_raw final data/raw "$BACKUP/raw.tar" "$BACKUP/COPIA_FINAL.txt" "job $SLURM_JOB_ID, nó $NODE, commit $work_commit" "$WORK" \
    | while IFS= read -r line; do log "$line"; done
  rc=${PIPESTATUS[0]}
  log "$(( SECONDS - t0 )) s na cópia final; ainda na memória do nó: $(pending_kb) kB"
  log "situação final:"; cat "$BACKUP/STATUS.txt"
  return "$rc"
}
if [[ -n "${STENCIL_COPY_ONLY:-}" ]]; then
  log "só a cópia final (STENCIL_COPY_ONLY): $WORK/data/raw -> $BACKUP/raw.tar"
  final_copy
  exit $?
fi
status  # a situação no início; durante a execução, ela fica no próprio nó (tmux, runs.csv)
# Parada pelo relógio do job, qualquer que seja a forma de execução (DEC-033); o USR1 do sbatch continua valendo.
"${low[@]}" bash "$SRC/experiments/runner/slurm/stop_at_deadline.sh" "$SLURM_JOB_ID" "$PWD/$STOP" "${STENCIL_STOP_MARGIN_S:-1500}" &
deadline_pid=$!

terminating=0  # 1 quando o Slurm está encerrando o job (TERM): só 30 s até o KILL (KillWait)
finished=0
finish() {
  (( finished )) && return
  finished=1
  kill "$deadline_pid" 2>/dev/null
  # Contêineres do usuário não ficam na árvore de processos do job: nada pode sobrar na GPU depois dele.
  podman ps -q 2>/dev/null | xargs -r podman stop -t $(( terminating ? 10 : 30 )) >/dev/null 2>&1
  if (( terminating )); then
    log "o Slurm está encerrando o job (TERM): sem a cópia final, para o job não terminar com E/S em andamento no /home." \
        "Os dados estão só em $WORK, no disco deste nó: numa próxima alocação dele, STENCIL_COMMIT=$work_commit continua a" \
        "campanha e copia no fim, e STENCIL_COPY_ONLY=1 STENCIL_COMMIT=$work_commit só copia"
    return
  fi
  final_copy
}
trap finish EXIT

# ---------------- (3)-(5) sessão: controles, build, testes, acurácia e campanha ----------------
session=(environment/pcad_session.sh --design "$DESIGN" --platform "$PLATFORM" --full --no-error-limits
         --runner-arg --campaign-id --runner-arg "$CAMPAIGN" --runner-arg --stop-file --runner-arg "$STOP")
# Acurácia (DEC-039): o desenho unificado a mede dentro da campanha (run_experiment.py); os antigos, antes dela.
[[ "$RUNNER" == run_experiment.py ]] \
  || session+=(--before-campaign "python3 experiments/runner/accuracy_stage.py --set $SET --design $DESIGN --stop-file $STOP")
# Fim do job para o executor unificado, que não começa uma fase que não termine antes dele (DEC-039); o vigia do prazo
# também pede a parada. Se o job for prorrogado depois daqui, a parada vem antes do necessário, nunca depois.
if left_s="$(bash "$SRC/experiments/runner/slurm/job_time_left.sh" "$SLURM_JOB_ID" 2>/dev/null)"; then
  export STENCIL_JOB_END_EPOCH=$(( $(date +%s) + left_s ))
fi
case "$LOCK_MODE" in
  fixed) session+=(--clock-mhz "$LOCK") ;;
  verify) session+=(--clock-verify-mhz "$LOCK") ;;
esac
(( resume )) && session+=(--runner-arg --resume --runner-arg --retry-failed)

ask_stop() { log "aviso $1: a campanha para entre duas linhas"; touch "$STOP"; }
"${session[@]}" &
session_pid=$!
trap 'ask_stop USR1' USR1
trap 'terminating=1; ask_stop TERM; kill -TERM "$session_pid" 2>/dev/null' TERM
rc=0
while :; do
  wait "$session_pid"; rc=$?
  kill -0 "$session_pid" 2>/dev/null || break  # um sinal interrompe o wait, e não a sessão
done
log "sessão terminou com código $rc"
if [[ -e "$STOP" ]]; then
  log "parada pedida: o mesmo comando, neste nó, continua de onde parou (se o ramo avançar antes, STENCIL_COMMIT=$work_commit)"
fi
exit "$rc"
