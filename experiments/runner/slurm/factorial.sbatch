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
#
# Para repetir o teste curto da automação: STENCIL_SET=smoke sbatch -p <partição> -w <nó> --time=01:00:00 <este arquivo>.
#
# Etapas: (1) confere nó, GPU, disco e imagem antes de alterar qualquer coisa; (2) cria uma cópia de trabalho no disco local do
# nó, no commit atual do repositório, que fica fixo nas retomadas; (3) por environment/pcad_session.sh: controles de CPU e GPU,
# build, suíte de testes e trava de clock verificada em cada execução; (4) medições de acurácia (accuracy_stage.py); (5) campanha
# de desempenho em blocos por réplica; (6) restaura os controles, e os dados em texto vão para a área do usuário a cada 20 min.
#
# Retomada: o mesmo comando continua de onde parou, sem repetir linhas, e refaz as que falharam (com as falhas registradas). Exige
# os binários da primeira sessão no disco local do nó. Se ele tiver sido limpo, os dados em texto voltam da área de cópia, mas a
# recompilação não é idêntica byte a byte, e o executor recusa continuar, sem alterar nada (DEC-031).
# Tempo: o aviso USR1 do Slurm, 25 min antes do limite, pede a parada entre duas linhas. Nada é interrompido no meio.
#
# Variáveis opcionais: STENCIL_SET (full ou smoke), STENCIL_PLATFORM, STENCIL_WORK, STENCIL_BACKUP, STENCIL_CLOCK_MHZ (0 roda a
# sonda). Situação da campanha: <área de cópia>/STATUS.txt.
set -uo pipefail
# A submissão pelo frontend traz o PATH dele, onde gcc e nvcc são outros programas: as ferramentas do nó vêm primeiro.
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH"

log() { echo "[$(date '+%F %T')] $*"; }
die() { log "ERRO: $*"; exit 1; }

SRC="${SLURM_SUBMIT_DIR:-$PWD}"
SET="${STENCIL_SET:-full}"
PLATFORM="${STENCIL_PLATFORM:-experiments/platforms/pcad-tupi-factorial.json}"
case "$SET" in
  full) DESIGN=experiments/design/precision_factorial.csv ;;
  smoke) DESIGN=experiments/design/precision_factorial_smoke.csv ;;
  *) die "STENCIL_SET deve ser full ou smoke: $SET" ;;
esac

# ---------------- (1) verificações: nada foi alterado até aqui ----------------
[[ -n "${SLURM_JOB_ID:-}" ]] || die "fora de um job do Slurm"
git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1 || die "submeta da raiz do repositório: $SRC não é um repositório Git"
[[ -f "$SRC/$PLATFORM" && -f "$SRC/$DESIGN" ]] || die "plataforma ou desenho inexistente em $SRC: $PLATFORM, $DESIGN"
site() {  # valor de site.<chave> da plataforma, com variáveis de ambiente e ~ expandidas
  python3 - "$SRC/$PLATFORM" "$1" <<'PY'
import json, os, sys
v = json.load(open(sys.argv[1])).get("site", {}).get(sys.argv[2])
print("" if v is None else os.path.expanduser(os.path.expandvars(str(v))))
PY
}
SCRATCH="$(site scratch)"
CONTAINER="${STENCIL_CONTAINER:-$(site container)}"
ARCHIVE="${STENCIL_IMAGE_ARCHIVE:-$(site image_archive)}"
LOCK="${STENCIL_CLOCK_MHZ:-$(site gpu_lock_mhz)}"
BG_CPUS="$(site background_cpus)"
MIN_FREE_GIB="$(site min_free_gib)"
WORK="${STENCIL_WORK:-$SCRATCH/stencil-factorial-$SET}"
BACKUP="${STENCIL_BACKUP:-$HOME/stencil-factorial-$SET}"
CAMPAIGN="factorial_${SET}_$(hostname -s)"
STOP=data/STOP
export STENCIL_CONTAINER="$CONTAINER" STENCIL_IMAGE_ARCHIVE="$ARCHIVE"

log "job $SLURM_JOB_ID em $(hostname -s); conjunto $SET; trabalho $WORK; cópias em $BACKUP"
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
# Num job em lote pode não haver sessão de login: o Podman sem root precisa do diretório do usuário.
uid="$(id -u)"
if [[ -d "/run/user/$uid" && -w "/run/user/$uid" ]]; then
  export XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus"
fi
podman info >/dev/null 2>&1 || die "podman info falhou (XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-}); ver loginctl enable-linger"

# ---------------- (2) cópia de trabalho ----------------
head_commit="$(git -C "$SRC" rev-parse HEAD)" || die "commit atual indisponível"
if [[ ! -d "$WORK/.git" ]]; then
  # A campanha fica presa ao commit da primeira sessão: uma retomada precisa dos mesmos binários.
  target="$head_commit"
  [[ -s "$BACKUP/COMMIT" ]] && target="$(cat "$BACKUP/COMMIT")"
  git clone -q "$SRC" "$WORK" || die "clone falhou"
  git -C "$WORK" checkout -q --detach "$target" || die "checkout de $target falhou"
fi
work_commit="$(git -C "$WORK" rev-parse HEAD)"
echo "$work_commit" >"$BACKUP/COMMIT"
[[ "$work_commit" == "$head_commit" ]] || log "aviso: a cópia de trabalho segue no commit $work_commit (retomada); o repositório está em $head_commit"
rodinia=third_party/rodinia_3.1/data/hotspot3D
if [[ -d "$SRC/$rodinia" ]]; then rsync -a "$SRC/$rodinia/" "$WORK/$rodinia/" || die "cópia dos dados do Rodinia falhou"; fi
cd "$WORK" || die "$WORK inacessível"
mkdir -p data/raw
rm -f "$STOP"
if [[ ! -d "data/raw/$CAMPAIGN" && -f "$BACKUP/raw/$CAMPAIGN/runs.csv" ]]; then
  log "disco local sem a campanha: restaurando os dados em texto de $BACKUP/raw"
  rsync -a "$BACKUP/raw/" data/raw/ || die "restauração falhou"
fi
export SLURM_SUBMIT_DIR="$WORK"   # campaign.sbatch trabalha a partir daqui
export SLURM_JOB_PARTITION="${SLURM_JOB_PARTITION:-$(squeue -h -j "$SLURM_JOB_ID" -o %P 2>/dev/null)}"
resume=0
[[ -d "data/raw/$CAMPAIGN" ]] && resume=1
(( resume )) && { export STENCIL_SKIP_DIAGNOSTIC=1; log "retomada da campanha $CAMPAIGN"; }

# ---------------- cópias periódicas e situação ----------------
low=(nice -n 19)
if [[ -n "$BG_CPUS" ]] && taskset -c "$BG_CPUS" true 2>/dev/null; then low=(taskset -c "$BG_CPUS" nice -n 19); fi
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
done = collections.Counter(x["replicate"] for x in last.values() if x["status"] in ("ok", "resource_unavailable"))
full = sum(done[k] == n for k, n in reps.items())
print(f"atualizado em {time.strftime('%F %T')}; job {job}; commit {commit}")
print(f"linhas: {len(last)} de {len(d)}; ok {by['ok']}; falhas {len(last) - by['ok'] - by['resource_unavailable']}")
print(f"réplicas completas: {full} de {len(reps)}; contaminadas {sum(x['contaminated'] == 'True' for x in r)}; clock fora da trava {sum(x.get('sm_clock_as_expected') == 'False' for x in r)}")
if r:
    print(f"última linha: {r[-1]['precision']} {r[-1]['workload_id']} réplica {r[-1]['replicate']}: {r[-1]['status']}")
PY
  [[ -f data/raw/accuracy_stage/report.csv ]] && { echo "acurácia:"; cat data/raw/accuracy_stage/report.csv; } >>"$BACKUP/STATUS.txt"
}
backup() {
  "${low[@]}" rsync -a --include='**/fields/***' --exclude='*.bin' --exclude='*.mp4' data/raw/ "$BACKUP/raw/" 2>&1 | tail -1
  status
}
status
(
  sleeper=""
  trap '[[ -n "$sleeper" ]] && kill "$sleeper" 2>/dev/null; exit 0' TERM
  while :; do sleep 1200 >/dev/null 2>&1 & sleeper=$!; wait "$sleeper"; backup; done
) &
backup_pid=$!

finished=0
finish() {
  (( finished )) && return
  finished=1
  kill "$backup_pid" 2>/dev/null
  # Contêineres do usuário não ficam na árvore de processos do job: nada pode sobrar na GPU depois dele.
  podman ps -q 2>/dev/null | xargs -r podman stop -t 30 >/dev/null 2>&1
  backup
  [[ -f "$(ls -1dt data/raw/session_* 2>/dev/null | head -1)/session.log" ]] && cp -f "$(ls -1dt data/raw/session_* | head -1)/session.log" "$BACKUP/" 2>/dev/null
  log "situação final:"; cat "$BACKUP/STATUS.txt"
}
trap finish EXIT

# ---------------- (3)-(5) sessão: controles, build, testes, acurácia e campanha ----------------
session=(environment/pcad_session.sh --design "$DESIGN" --platform "$PLATFORM" --full --no-error-limits
         --before-campaign "python3 experiments/runner/accuracy_stage.py --set $SET --design $DESIGN --stop-file $STOP"
         --runner-arg --campaign-id --runner-arg "$CAMPAIGN" --runner-arg --stop-file --runner-arg "$STOP")
[[ -n "$LOCK" && "$LOCK" != 0 ]] && session+=(--clock-mhz "$LOCK")
(( resume )) && session+=(--runner-arg --resume --runner-arg --retry-failed)

ask_stop() { log "aviso $1: a campanha para entre duas linhas"; touch "$STOP"; }
"${session[@]}" &
session_pid=$!
trap 'ask_stop USR1' USR1
trap 'ask_stop TERM; kill -TERM "$session_pid" 2>/dev/null' TERM
rc=0
while :; do
  wait "$session_pid"; rc=$?
  kill -0 "$session_pid" 2>/dev/null || break  # um sinal interrompe o wait, e não a sessão
done
log "sessão terminou com código $rc"
if [[ -e "$STOP" ]]; then log "parada pedida: submeta o mesmo comando para continuar"; fi
exit "$rc"
