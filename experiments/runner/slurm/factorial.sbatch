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
# Conjunto full (desenho v2, DEC-041): 15 réplicas de 1.024 tratamentos = 15.360 execuções de desempenho por nó, CUDA Graphs
# desligado; os números de cada desenho estão no .meta.json ao lado dele.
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
# Variáveis opcionais: STENCIL_SET (full, smoke, validation ou acceptance), STENCIL_COMMIT (padrão: o atual), STENCIL_PLATFORM, STENCIL_WORK (padrão
# <scratch>/stencil-factorial-<conjunto>-<commit>), STENCIL_BACKUP (padrão ~/stencil-factorial-<conjunto>/<commit>/<nó>),
# STENCIL_CLOCK_MHZ (0 roda a sonda), STENCIL_STOP_MARGIN_S (1500), STENCIL_FINAL_COPY_MIN_S (900: tempo mínimo de job para a
# cópia final), STENCIL_COPY_ONLY=1 (só a cópia final dos dados que ficaram neste nó), STENCIL_DRY_RUN=1 (só mostra os valores
# resolvidos e a verificação prévia; nada é alterado), STENCIL_SKIP_PREFLIGHT=1. <commit> = os 7 primeiros caracteres.
# Coleta fragmentada (DEC-040, DEC-044; shard.sbatch e shards.py, que definem estas variáveis): STENCIL_SHARD_LEDGER (livro
# da cadeia de jobs: cada sessão executa a sua linha da distribuição prévia, que shards.py limit lê no livro), STENCIL_UNTIL
# (sem cadeia: etapa em que a sessão para, setup, evidence:N ou timed:N; as etapas pendentes anteriores rodam antes, na
# mesma ordem da execução completa), STENCIL_TIME_LIMIT_S (tempo usado deste job, contado do início deste script),
# STENCIL_COSTS (CSV com a duração medida de cada tratamento, só para decidir se a próxima etapa cabe no job),
# STENCIL_REPLICATES (A..B: só esses blocos de réplica neste nó; aceita só numa cadeia criada com shards.py plan
# --replicates, nunca do ambiente de uma execução direta, DEC-044), STENCIL_COPY_MODE (final, o padrão; part = só o que mudou
# desde a última parte, em <área de cópia>/parts/; none), STENCIL_KEEP_REFERENCES=1 (as referências FP64 ficam no nó entre
# as sessões) e STENCIL_RESUME_SKIP_TESTS=1 (numa retomada, a suíte de testes, já feita com os mesmos binários, não se repete).
# Situação da campanha: <área de cópia>/STATUS.txt, no início e no fim; durante, no nó (tmux, runs.csv no scratch).
set -uo pipefail
# O bash lê um script aos poucos, enquanto o executa: um git pull que troque este arquivo durante uma execução de dias
# (bash <este arquivo>, num salloc) faria o resto dela rodar outro texto. Dentro de um bloco, ele é lido inteiro antes.
{
# A submissão pelo frontend traz o PATH dele, onde gcc e nvcc são outros programas: as ferramentas do nó vêm primeiro.
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH"

log() { echo "[$(date '+%F %T')] $*"; }
# Num job de uma cadeia, uma parada antes da sessão (finish ainda não armado) fica no livro com o motivo (DEC-044): conta
# como job sem progresso, e duas seguidas interrompem a cadeia, em vez de ela se esgotar sem dizer por quê.
record_early_exit() {
  (( ${finish_armed:-0} )) || [[ -z "${STENCIL_SHARD_LEDGER:-}" || -z "${SLURM_JOB_ID:-}" ]] && return 0
  local tool="${STENCIL_ORCH:-$SRC}/experiments/runner/slurm/shards.py"
  local record=(python3 "$tool" record --early-exit --reason "$1" --ledger "$STENCIL_SHARD_LEDGER" --job "$SLURM_JOB_ID" --rc 1)
  if command -v timeout >/dev/null 2>&1; then timeout -s KILL 20 "${record[@]}"; else "${record[@]}"; fi >/dev/null 2>&1
  return 0
}
die() { log "ERRO: $*"; record_early_exit "$*"; exit 1; }
JOB_START_EPOCH="$(date +%s)"

SRC="${SLURM_SUBMIT_DIR:-$PWD}"
runtime="${STENCIL_ORCH:-$SRC}/environment/reprohpc_runtime.sh"
if [[ -r "$runtime" ]]; then
  source "$runtime"
  stencil_reprohpc_runtime || die "cannot initialize the pinned ReproHPC worker"
fi
# Avisos do Slurm antes da sessão (DEC-041, achado R6): um TERM encerra o job sem medir, registrando-o no livro da
# cadeia (com no máximo 20 s, dentro dos 30 s até o KILL); um USR1 fica guardado e vira o pedido de parada quando a
# sessão começar. Os avisos durante a sessão são tratados mais abaixo.
terminating=0 early_usr1=0 finish_armed=0
trap 'terminating=1; log "aviso TERM antes da sessão: o job termina sem medir"
      (( finish_armed )) || [[ -z "${STENCIL_SHARD_LEDGER:-}" ]] || timeout -s KILL 20 python3 "${STENCIL_ORCH:-$SRC}/experiments/runner/slurm/shards.py" \
        record --killed --ledger "$STENCIL_SHARD_LEDGER" --job "$SLURM_JOB_ID" --rc 143 >/dev/null 2>&1
      exit 143' TERM
trap 'early_usr1=1' USR1
# Job de uma cadeia de fragmentos (shard.sbatch, DEC-040): o limite, os custos e as réplicas vêm do livro da cadeia; se
# ela foi interrompida ou a campanha já terminou, o job acaba aqui, sem tocar em nada. shard.sbatch extrai a orquestração
# do commit da cadeia (STENCIL_ORCH): o repositório do /home pode ter avançado desde a submissão.
if [[ -n "${STENCIL_SHARD_LEDGER:-}" ]]; then
  shard_env="$(python3 "${STENCIL_ORCH:-$SRC}/experiments/runner/slurm/shards.py" job-env --ledger "$STENCIL_SHARD_LEDGER")"
  shard_rc=$?
  eval "$shard_env"
  (( shard_rc == 3 )) && exit 0
  (( shard_rc == 0 )) || die "livro da cadeia ilegível: $STENCIL_SHARD_LEDGER"
  log "job ${STENCIL_SHARD:-?} da cadeia $STENCIL_SHARD_LEDGER (executa a sua linha da distribuição prévia, DEC-044)"
fi
# A divisão dos blocos entre nós confunde o nó com os blocos (DEC-044): só uma cadeia criada com shards.py plan --replicates
# a faz. Fora dela, uma STENCIL_REPLICATES esquecida no ambiente nunca restringe a execução.
if [[ -n "${STENCIL_REPLICATES:-}" && -z "${STENCIL_SHARD_LEDGER:-}" ]]; then
  die "STENCIL_REPLICATES=$STENCIL_REPLICATES fora de uma cadeia: a divisão dos blocos entre nós só é feita com shards.py" \
      "plan --replicates A..B (DEC-044); sem ela, cada nó roda todos os blocos. Nada foi alterado"
fi
SET="${STENCIL_SET:-full}"
case "$SET" in
  full) DESIGN=experiments/design/precision_factorial.csv ;;
  smoke) DESIGN=experiments/design/precision_factorial_smoke.csv ;;
  validation) DESIGN=experiments/design/precision_factorial_validation.csv ;;  # validação das estratégias (DEC-045)
  acceptance) DESIGN=experiments/design/precision_factorial_acceptance.csv ;;  # conferência das regras (DEC-046)
  *) die "STENCIL_SET deve ser full, smoke, validation ou acceptance: $SET" ;;
esac
# Outro desenho do mesmo fluxo (DEC-041): a investigação dirigida (investigation.sbatch), com pasta de trabalho, cópias e
# campanha pelo nome do experimento do desenho.
DESIGN="${STENCIL_DESIGN:-$DESIGN}"

# ---------------- (1) verificações: nada foi alterado até aqui ----------------
[[ -n "${SLURM_JOB_ID:-}" ]] || die "fora de um job do Slurm (num nó alocado por salloc: export SLURM_JOB_ID=<job>)"
git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1 || die "submeta da raiz do repositório: $SRC não é um repositório Git"
# O commit desta execução: o atual (a versão mais recente) ou o de STENCIL_COMMIT (continuar uma execução anterior).
RUN_COMMIT="$(git -C "$SRC" rev-parse --verify --quiet "${STENCIL_COMMIT:-HEAD}^{commit}")" \
  || die "commit ${STENCIL_COMMIT:-HEAD} inexistente em $SRC"
C7="${RUN_COMMIT:0:7}"
# Orquestração (DEC-041, achado P3): os scripts, o desenho e a plataforma do commit desta execução, e não os do repositório
# do /home, que pode ter avançado (git pull) desde a submissão. shard.sbatch já os extrai (STENCIL_ORCH); numa execução
# direta, vale o próprio repositório se ele estiver nesse commit sem alterações, senão uma extração do commit em /tmp.
if [[ -n "${STENCIL_ORCH:-}" ]]; then
  ORCH="$STENCIL_ORCH"
elif [[ "$(git -C "$SRC" rev-parse HEAD)" == "$RUN_COMMIT" && -z "$(git -C "$SRC" status --porcelain -- experiments environment)" ]]; then
  ORCH="$SRC"
else
  ORCH="$(mktemp -d "${TMPDIR:-/tmp}/stencil-orch-$C7.XXXXXX")" || die "pasta temporária da orquestração"
  git -C "$SRC" archive "$RUN_COMMIT" experiments environment | tar -x -C "$ORCH" \
    || die "extração da orquestração do commit $C7 falhou"
fi
# Uma saída antes de finish (verificação, erro) também remove a extração; depois, finish o faz.
trap '[[ "${ORCH:-}" == */stencil-orch-* ]] && rm -rf "$ORCH"' EXIT
NODE="$(hostname -s)"
ARCH="$(uname -m)"
export SLURM_JOB_PARTITION="${SLURM_JOB_PARTITION:-$(squeue -h -j "$SLURM_JOB_ID" -o %P 2>/dev/null)}"
# A plataforma vem da partição (DEC-033); STENCIL_PLATFORM escolhe outra.
case "$SLURM_JOB_PARTITION" in
  grace) PLATFORM="${STENCIL_PLATFORM:-experiments/platforms/pcad-grace-factorial.json}" ;;
  *) PLATFORM="${STENCIL_PLATFORM:-experiments/platforms/pcad-tupi-factorial.json}" ;;
esac
[[ -f "$ORCH/$PLATFORM" && -f "$ORCH/$DESIGN" ]] || die "plataforma ou desenho inexistente no commit $C7: $PLATFORM, $DESIGN"
# Executor do desenho (DEC-039): run_experiment.py no unificado (DEC-038), com a acurácia dentro da campanha. É conferido
# de novo na cópia de trabalho, que pode ser de outro commit (STENCIL_COMMIT).
RUNNER="$(python3 "$ORCH/experiments/runner/common.py" design-runner "$ORCH/$DESIGN")" || die "executor do desenho indefinido"
RUNNER="${RUNNER##*/}"
DEVICE="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("device", 0))' "$ORCH/$PLATFORM")"
GPU_MODEL="$(nvidia-smi -i "$DEVICE" --query-gpu=name --format=csv,noheader 2>/dev/null | head -n 1)"
site() {  # site.<chave> para este nó (escalar, ou mapa por nó, modelo de GPU e arquitetura), com variáveis e ~ expandidas
  python3 "$ORCH/experiments/runner/common.py" site "$ORCH/$PLATFORM" "$1" --node "$NODE" --arch "$ARCH" --gpu "$GPU_MODEL"
}
SCRATCH="$(site scratch)"
CONTAINER="${STENCIL_CONTAINER:-$(site container)}"
ARCHIVE="${STENCIL_IMAGE_ARCHIVE:-$(site image_archive)}"
# Trava da GPU (DEC-033), comum para o mesmo modelo de GPU: "fixed" = aplicada direto (já sustentada neste nó, ou dada
# em STENCIL_CLOCK_MHZ); "verify" = a do modelo, verificada sob carga nesta placa antes de medir; "probe" = a sonda
# escolhe o maior clock aceito e estável nesta GPU (modelo sem trava, ou STENCIL_CLOCK_MHZ=0).
read -r LOCK_MODE LOCK < <(python3 "$ORCH/experiments/runner/common.py" lock-plan "$ORCH/$PLATFORM" --node "$NODE" \
                             --arch "$ARCH" --gpu "$GPU_MODEL")
[[ -n "${LOCK_MODE:-}" ]] || die "trava da GPU indefinida (STENCIL_CLOCK_MHZ=${STENCIL_CLOCK_MHZ:-} inválido?)"
LOCK="${LOCK:-}"
BG_CPUS="$(site background_cpus)"
MIN_FREE_GIB="$(site min_free_gib)"
MIN_FREE_GIB="${MIN_FREE_GIB:-150}"
[[ -n "$SCRATCH" ]] || die "a plataforma $PLATFORM não define site.scratch para $NODE"
# Layout dos dados (DEC-041, decisão do usuário): results/raw/<commit7>-<experimento>-<nó>-<UTC>, com o experimento declarado
# no desenho (factorial-full, factorial-smoke, investigation); um desenho sem esse nome usa o layout antigo
# (data/raw/factorial_...).
EXPERIMENT="$(python3 -c 'import json, os, sys
p = os.path.splitext(sys.argv[1])[0] + ".meta.json"
print(json.load(open(p)).get("experiment", "") if os.path.exists(p) else "")' "$ORCH/$DESIGN")"
STEM="stencil-factorial-$SET"
[[ -n "${STENCIL_DESIGN:-}" ]] && STEM="stencil-${EXPERIMENT:-$(basename "$DESIGN" .csv)}"
WORK="${STENCIL_WORK:-$SCRATCH/$STEM-$C7}"
# Uma pasta de cópias por commit e por nó: a campanha (com a acurácia, no desenho unificado), o commit e a situação de
# uma execução não se misturam com os de outro nó nem com os de outra versão do código (DEC-033).
BACKUP="${STENCIL_BACKUP:-$HOME/$STEM/$C7/$NODE}"
if [[ -n "$EXPERIMENT" ]]; then
  RAW_ROOT=results/raw
  CAMPAIGN=""  # decidido na cópia de trabalho: a pasta existente deste commit, experimento e nó, ou uma nova
else
  RAW_ROOT=data/raw
  CAMPAIGN="factorial_${SET}_${NODE}_$C7"
fi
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
  *) lock_note="calibrada nesta sessão (varredura sem trava, verificação sob carga e degraus abaixo; DIFF-43)" ;;
esac
log "job $SLURM_JOB_ID em $NODE ($ARCH, ${GPU_MODEL:-GPU não identificada}, partição ${SLURM_JOB_PARTITION:-?}); conjunto $SET; plataforma $PLATFORM; executor $RUNNER"
log "commit $C7${STENCIL_COMMIT:+ (STENCIL_COMMIT)}; trabalho $WORK; cópias em $BACKUP; trava $lock_note; CPUs de fundo ${BG_CPUS:-nenhuma}"
preflight=(python3 "$ORCH/experiments/runner/preflight.py" --src "$SRC" --platform "$ORCH/$PLATFORM" --set "$SET" --node "$NODE"
           --commit "$RUN_COMMIT" --gpu-model "$GPU_MODEL" --scratch "$SCRATCH" --container "$CONTAINER" --archive "$ARCHIVE"
           --lock "$LOCK" --lock-mode "$LOCK_MODE" --background "$BG_CPUS" --min-free-gib "$MIN_FREE_GIB" --work "$WORK"
           --backup "$BACKUP")
if [[ -n "${STENCIL_DRY_RUN:-}" ]]; then
  "${preflight[@]}"
  exit $?
fi
if [[ -n "${STENCIL_COPY_ONLY:-}" ]]; then
  # Só a cópia final de uma execução que ficou no disco do nó (job encerrado antes da cópia): nem GPU nem medição.
  [[ -d "$WORK/$RAW_ROOT" ]] || die "nada a copiar: $WORK/$RAW_ROOT não existe neste nó"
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

# Em lote (sbatch), a saída deste script iria para o /home durante as medições (o arquivo --output fica na pasta da
# submissão): ela continua no disco do nó, e o arquivo do Slurm fica só com o começo e este caminho. No fim, uma cópia
# vai para a área de cópias. STENCIL_LOCAL_LOG=0 mantém tudo no arquivo do Slurm.
JOB_LOG=""
if [[ -n "${SLURMD_NODENAME:-}" && "${STENCIL_LOCAL_LOG:-1}" == 1 && -d "$SCRATCH" ]]; then
  JOB_LOG="$SCRATCH/stencil-factorial-$NODE-$SLURM_JOB_ID.out"
  log "a saída continua em $NODE:$JOB_LOG (disco do nó; cópia em $BACKUP/job-$SLURM_JOB_ID.out no fim)"
  exec >>"$JOB_LOG" 2>&1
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
# Orquestração deste job (achado P3): o SHA-256 dos scripts que ele executa, ao lado dos registros de cada job.
(cd "$ORCH" && sha256sum experiments/runner/slurm/factorial.sbatch experiments/runner/slurm/shard.sbatch \
   experiments/runner/slurm/shards.py experiments/runner/slurm/copy_raw.sh experiments/runner/slurm/stop_at_deadline.sh \
   environment/pcad_session.sh environment/hpc_controls.sh experiments/runner/preflight.py experiments/runner/common.py \
   2>/dev/null) >"$BACKUP/orchestration-$SLURM_JOB_ID.sha256"
log "orquestração do commit $C7 em $ORCH; SHA-256 em $BACKUP/orchestration-$SLURM_JOB_ID.sha256"
[[ "$work_commit" == "$head_commit" ]] \
  || log "aviso: execução do commit $work_commit (STENCIL_COMMIT); o repositório está em $head_commit"
rodinia=third_party/rodinia_3.1/data/hotspot3D
if [[ -z "${STENCIL_COPY_ONLY:-}" && -d "$SRC/$rodinia" ]]; then
  rsync -a "$SRC/$rodinia/" "$WORK/$rodinia/" || die "cópia dos dados do Rodinia falhou"
fi
cd "$WORK" || die "$WORK inacessível"
# Daqui em diante, as ferramentas são as da cópia de trabalho, no commit desta execução: um git pull no repositório do
# /home durante uma execução de dias não troca os scripts que ela ainda vai chamar (vigia do prazo, cópia final).
TOOLS="$ORCH/experiments/runner"
[[ -f experiments/runner/slurm/copy_raw.sh && -f experiments/runner/slurm/stop_at_deadline.sh ]] && TOOLS="$WORK/experiments/runner"
# O executor do commit desta execução; um commit anterior ao DEC-039 só tinha run_campaign.py.
RUNNER="$(python3 experiments/runner/common.py design-runner "$DESIGN" 2>/dev/null)" || RUNNER=run_campaign.py
RUNNER="${RUNNER##*/}"
mkdir -p "$RAW_ROOT"
# A pasta do arquivo de parada: uma cópia de trabalho nova não tem data/ (layout results/, DEC-041), e sem ela nem o vigia do
# prazo, nem o aviso TERM, nem o executor conseguiam pedir a parada (validação na tupi1, 10/11).
mkdir -p "$(dirname "$STOP")" || die "não foi possível criar a pasta de $STOP"
# A campanha deste commit, experimento e nó, se já existe neste disco (retomada).
find_campaign() {
  [[ -n "$EXPERIMENT" ]] || { [[ -d "$RAW_ROOT/$CAMPAIGN" ]] && echo "$CAMPAIGN"; return; }
  python3 experiments/runner/common.py find-raw "$RAW_ROOT" "$C7" "$EXPERIMENT" "$NODE"
}
in_tar() {  # a campanha deste commit, experimento e nó dentro de um arquivo tar da área de cópia
  if [[ -n "$EXPERIMENT" ]]; then tar -tf "$1" 2>/dev/null | grep -qE "^\./$C7-$EXPERIMENT-$NODE-[0-9]{8}T[0-9]{6}Z/runs\.csv$"
  else tar -tf "$1" "./$CAMPAIGN/runs.csv" >/dev/null 2>&1; fi
}
if [[ -z "${STENCIL_COPY_ONLY:-}" ]]; then
  rm -f "$STOP"
  local_campaign="$(find_campaign)"
  if [[ -z "$local_campaign" ]] && compgen -G "$BACKUP/parts/part-[0-9][0-9][0-9][0-9].tar" >/dev/null; then
    # Coleta fragmentada (DEC-040): o raw.tar, se houver, e as partes, na ordem em que foram gravados, cada um conferido.
    log "disco local sem a campanha: restaurando os dados em texto de $BACKUP (raw.tar e parts/)"
    python3 "$ORCH/experiments/runner/slurm/shards.py" restore "$BACKUP" "$RAW_ROOT" || die "restauração falhou"
  elif [[ -z "$local_campaign" && -f "$BACKUP/raw.tar" ]] && in_tar "$BACKUP/raw.tar"; then
    log "disco local sem a campanha: restaurando os dados em texto de $BACKUP/raw.tar"
    (cd "$BACKUP" && sha256sum --quiet -c raw.tar.sha256) || die "$BACKUP/raw.tar não confere com raw.tar.sha256"
    tar -xf "$BACKUP/raw.tar" -C "$RAW_ROOT" || die "restauração falhou"
  elif [[ -z "$local_campaign" && -n "$CAMPAIGN" && -f "$BACKUP/raw/$CAMPAIGN/runs.csv" ]]; then  # arquivo por arquivo (antes do DEC-039)
    log "disco local sem a campanha: restaurando os dados em texto de $BACKUP/raw"
    rsync -a "$BACKUP/raw/" "$RAW_ROOT/" || die "restauração falhou"
  fi
fi
if [[ -n "$EXPERIMENT" ]]; then  # a pasta da campanha: a existente (retomada) ou uma nova, com o instante de agora
  CAMPAIGN="$(find_campaign)"
  [[ -n "$CAMPAIGN" ]] || CAMPAIGN="$(python3 experiments/runner/common.py raw-id "$EXPERIMENT" --node "$NODE" --commit "$C7")"
  [[ -n "$CAMPAIGN" ]] || die "identificador da campanha indefinido"
fi
export SLURM_SUBMIT_DIR="$WORK"   # campaign.sbatch trabalha a partir daqui
resume=0
[[ -d "$RAW_ROOT/$CAMPAIGN" ]] && resume=1
(( resume )) && { export STENCIL_SKIP_DIAGNOSTIC=1; log "retomada da campanha $CAMPAIGN"; }
# Numa retomada, a trava é a que a campanha registrou na primeira sessão (inputs/platform.json): o executor recusa outra, e
# só depois do build e dos testes; uma nova sonda poderia escolher outro clock, e a verificação sob carga já foi feita.
if (( resume )) && [[ -f "$RAW_ROOT/$CAMPAIGN/inputs/platform.json" ]]; then
  recorded="$(python3 -c 'import json, sys
v = (json.load(open(sys.argv[1])).get("controls") or {}).get("expect_sm_clock_mhz")
print("none" if v is None else int(v))' "$RAW_ROOT/$CAMPAIGN/inputs/platform.json")" || die "trava registrada da campanha ilegível"
  if [[ -n "${STENCIL_CLOCK_MHZ:-}" && "${STENCIL_CLOCK_MHZ}" != 0 && "$STENCIL_CLOCK_MHZ" != "$recorded" ]]; then
    die "a campanha $CAMPAIGN foi medida com a trava $recorded MHz, e STENCIL_CLOCK_MHZ pede $STENCIL_CLOCK_MHZ: nada foi alterado"
  fi
  if [[ "$recorded" == none ]]; then LOCK_MODE=none LOCK=""; log "trava da retomada: nenhuma, como na primeira sessão da campanha"
  else LOCK_MODE=fixed LOCK="$recorded"; log "trava da retomada: $LOCK MHz, a da primeira sessão da campanha, aplicada direto"; fi
fi
# Coleta fragmentada (DEC-040): o executor desta cópia de trabalho precisa conhecer as opções.
COPY_MODE="${STENCIL_COPY_MODE:-final}"
case "$COPY_MODE" in final|part|none) ;; *) die "STENCIL_COPY_MODE deve ser final, part ou none: $COPY_MODE" ;; esac
fragment_args=()
if [[ -n "${STENCIL_UNTIL:-}${STENCIL_COSTS:-}${STENCIL_KEEP_REFERENCES:-}" || "$COPY_MODE" == part ]]; then
  grep -q -- '--until' "experiments/runner/$RUNNER" 2>/dev/null && grep -q ' part)' experiments/runner/slurm/copy_raw.sh 2>/dev/null \
    || die "o commit $C7 não tem a coleta fragmentada (DEC-040): use a execução completa ou um commit mais novo"
  [[ -z "${STENCIL_UNTIL:-}" ]] || fragment_args+=(--runner-arg --until --runner-arg "$STENCIL_UNTIL")
  if [[ -n "${STENCIL_COSTS:-}" ]]; then
    [[ -f "$STENCIL_COSTS" ]] || die "STENCIL_COSTS inexistente: $STENCIL_COSTS"
    mkdir -p data/shards && cp -f "$STENCIL_COSTS" data/shards/costs.csv || die "cópia de $STENCIL_COSTS falhou"
    fragment_args+=(--runner-arg --costs --runner-arg data/shards/costs.csv)
  fi
  [[ -z "${STENCIL_KEEP_REFERENCES:-}" ]] || fragment_args+=(--runner-arg --keep-references)
fi
if [[ -n "${STENCIL_REPLICATES:-}" ]]; then
  [[ "$STENCIL_REPLICATES" =~ ^[0-9]+\.\.[0-9]+$ ]] || die "STENCIL_REPLICATES deve ser A..B: $STENCIL_REPLICATES"
  fragment_args+=(--runner-arg --select --runner-arg "replicate=$STENCIL_REPLICATES")
fi
STOP_MARGIN_S="${STENCIL_STOP_MARGIN_S:-1500}"

# ---------------- tarefas de fundo, situação e cópia final ----------------
# Durante a execução, nada é copiado para o /home: nenhuma E/S de rede ou de disco a mais disputa a máquina com as medições
# (decisão do usuário, DEC-033). Só o vigia do prazo roda em paralelo, nas CPUs de fundo: as da plataforma para este nó;
# "auto" = longe das CPUs de medição (common.py background-cpus).
if [[ "$BG_CPUS" == auto ]]; then BG_CPUS="$(python3 "$TOOLS/common.py" background-cpus "$PLATFORM")"; fi
low=(nice -n 19)
if [[ -n "$BG_CPUS" ]] && taskset -c "$BG_CPUS" true 2>/dev/null; then
  low=(taskset -c "$BG_CPUS" nice -n 19)
  log "tarefas de fundo (vigia do prazo, situação, cópia final) nas CPUs $BG_CPUS"
else
  log "aviso: tarefas de fundo sem CPUs fixas (${BG_CPUS:-nenhuma disponível}), só com nice 19"
fi
status() {
  "${low[@]}" python3 - "$DESIGN" "$RAW_ROOT/$CAMPAIGN/runs.csv" "$SLURM_JOB_ID" "$work_commit" <<'PY' >"$BACKUP/STATUS.txt" 2>&1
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
# Contam as linhas cuja última tentativa ficou contaminada ou fora da trava; as tentativas refeitas vêm à parte. Fora da
# trava é o veredito da regra de validade (invalid_reasons, de rowstate.validity), que só julga o clock de uma execução ok
# com amostras do NVML: uma recusa (código 5 ou 6) termina antes da primeira amostra e não conta (DEC-046).
off_lock = sum("sm_clock" in (x.get("invalid_reasons") or "").split(";") for x in last.values())
print(f"réplicas completas: {full} de {len(reps)}; contaminadas {sum(x['contaminated'] == 'True' for x in last.values())}; "
      f"clock fora da trava {off_lock}; "
      f"tentativas refeitas {len(r) - len(last)}")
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
copy_raw() { "${low[@]}" bash "$TOOLS/slurm/copy_raw.sh" "$@"; }
pending_kb() { awk '/^(Dirty|Writeback):/ {s += $2} END {print s + 0}' /proc/meminfo; }
final_copy() {  # a única cópia para o /home (copy_raw.sh): com tempo de sobra, sync e conferência; código 1 se não ficou completa
  local skip latest rc t0=$SECONDS
  # Só começa com tempo de sobra: o job não pode terminar com E/S em andamento no /home, que deixa processos presos e
  # tira o nó de serviço ("Kill task failed"; DEC-033).
  if [[ "$COPY_MODE" == none ]]; then
    status
    log "sem cópia para o /home (STENCIL_COPY_MODE=none): os dados estão só em $WORK, no disco deste nó"
    return 0
  fi
  # O tempo que a cópia leva entra na conta (copy_raw.sh can-copy): dezenas de GiB não cabem nos 15 min mínimos.
  skip="$(copy_raw can-copy "$SLURM_JOB_ID" "${STENCIL_FINAL_COPY_MIN_S:-900}" "$RAW_ROOT" "$([[ "$COPY_MODE" == part ]] && echo part)")"
  if [[ -n "$skip" ]]; then
    log "$skip: sem a cópia final; os dados estão só em $WORK, no disco deste nó" \
        "(para copiar depois, neste nó: STENCIL_COPY_ONLY=1 STENCIL_COMMIT=$work_commit)"
    return 1
  fi
  latest="$(ls -1dt "$RAW_ROOT"/session_* "$RAW_ROOT/$C7-session-$NODE-"* 2>/dev/null | head -1)"
  [[ -f "$latest/session.log" ]] && cp -f "$latest/session.log" "$BACKUP/" 2>/dev/null
  [[ -n "$JOB_LOG" ]] && cp -f "$JOB_LOG" "$BACKUP/job-$SLURM_JOB_ID.out" 2>/dev/null
  status
  # tar único no scratch, cópia, sync no /home e no scratch, conferência pelo SHA-256 e o resultado em COPIA_FINAL.txt.
  if [[ "$COPY_MODE" == part ]]; then
    # Coleta fragmentada (DEC-040): só o que mudou desde a última parte conferida.
    copy_raw part "$RAW_ROOT" "$BACKUP/parts" "$BACKUP/COPIA_FINAL.txt" "job $SLURM_JOB_ID, nó $NODE, commit $work_commit" "$WORK" \
      | while IFS= read -r line; do log "$line"; done
    rc=${PIPESTATUS[0]}
  else
    copy_raw final "$RAW_ROOT" "$BACKUP/raw.tar" "$BACKUP/COPIA_FINAL.txt" "job $SLURM_JOB_ID, nó $NODE, commit $work_commit" "$WORK" \
      | while IFS= read -r line; do log "$line"; done
    rc=${PIPESTATUS[0]}
  fi
  log "$(( SECONDS - t0 )) s na cópia final; ainda na memória do nó: $(pending_kb) kB"
  log "situação final:"; cat "$BACKUP/STATUS.txt"
  return "$rc"
}
if [[ -n "${STENCIL_COPY_ONLY:-}" ]]; then
  log "só a cópia final (STENCIL_COPY_ONLY): $WORK/$RAW_ROOT -> $BACKUP ($COPY_MODE)"
  final_copy
  exit $?
fi
status  # a situação no início; durante a execução, ela fica no próprio nó (tmux, runs.csv)
# A parada tem de deixar tempo para a cópia: a do que já está no disco é estimada agora, antes de qualquer medição
# (durante a execução, nada lê o disco), e a margem cresce com ela. O que a sessão ainda vai gravar não entra na conta.
if [[ "$COPY_MODE" != none && -d "$RAW_ROOT/$CAMPAIGN" ]]; then
  copy_s="$(copy_raw estimate "$RAW_ROOT" "$([[ "$COPY_MODE" == part ]] && echo part)" 2>/dev/null)"
  if [[ "$copy_s" =~ ^[0-9]+$ ]] && (( copy_s + 600 > STOP_MARGIN_S )); then
    log "margem da parada: $(( copy_s + 600 )) s antes do fim do job, e não $STOP_MARGIN_S s (a cópia do que já existe leva cerca de $copy_s s)"
    STOP_MARGIN_S=$(( copy_s + 600 ))
  fi
fi
export STENCIL_STOP_MARGIN_S="$STOP_MARGIN_S"
# Parada pelo relógio do job, qualquer que seja a forma de execução (DEC-033); o USR1 do sbatch continua valendo.
"${low[@]}" bash "$TOOLS/slurm/stop_at_deadline.sh" "$SLURM_JOB_ID" "$PWD/$STOP" "$STOP_MARGIN_S" &
deadline_pid=$!

# Cadeia de fragmentos: a fila é reposta já, antes de qualquer medição (se este job for encerrado pelo Slurm, o seguinte
# já está na fila), e de novo no fim, com o progresso registrado.
shard_tool() { "${low[@]}" python3 "$TOOLS/slurm/shards.py" "$@" 2>&1 | while IFS= read -r line; do log "cadeia: $line"; done; }
[[ -z "${STENCIL_SHARD_LEDGER:-}" ]] || shard_tool submit --continue --ledger "$STENCIL_SHARD_LEDGER"
# terminating (definido no início) vira 1 quando o Slurm está encerrando o job (TERM): só 30 s até o KILL (KillWait).
finished=0
notify() {  # aviso opcional pelo ntfy (DEC-041): o tópico vem do ambiente de quem submete (NTFY_TOPIC), nunca do repositório
  [[ -n "${NTFY_TOPIC:-}" ]] && command -v curl >/dev/null 2>&1 || return 0
  timeout -s KILL 10 curl -s -m 8 -H "Title: stencil $NODE job $SLURM_JOB_ID" -d "$1" \
    "${NTFY_SERVER:-https://ntfy.sh}/$NTFY_TOPIC" >/dev/null 2>&1 || true
}
finish() {
  (( finished )) && return
  finished=1
  kill "$deadline_pid" 2>/dev/null
  # Contêineres do usuário não ficam na árvore de processos do job: nada pode sobrar na GPU depois dele. Só os desta sessão
  # (rótulo stencil.job, posto por pcad_session.sh e campaign.sbatch; DEC-041, achado R6), e não outros do usuário no nó.
  podman ps -q --filter "label=stencil.job=$SLURM_JOB_ID" 2>/dev/null \
    | xargs -r podman stop -t $(( terminating ? 10 : 30 )) >/dev/null 2>&1
  if (( terminating )); then
    log "o Slurm está encerrando o job (TERM): sem a cópia final, para o job não terminar com E/S em andamento no /home." \
        "Os dados estão só em $WORK, no disco deste nó: numa próxima alocação dele, STENCIL_COMMIT=$work_commit continua a" \
        "campanha e copia no fim, e STENCIL_COPY_ONLY=1 STENCIL_COMMIT=$work_commit só copia"
    # O livro da cadeia registra o job assim mesmo (achado R6): um registro pequeno, com no máximo 20 s.
    [[ -z "${STENCIL_SHARD_LEDGER:-}" ]] || timeout -s KILL 20 "${low[@]}" python3 "$TOOLS/slurm/shards.py" record \
      --ledger "$STENCIL_SHARD_LEDGER" --job "$SLURM_JOB_ID" --rc 143 --campaign "$WORK/$RAW_ROOT/$CAMPAIGN" >/dev/null 2>&1
    notify "encerrado pelo Slurm (TERM) durante a sessão; dados no disco do nó"
    return
  fi
  final_copy
  [[ -z "${STENCIL_SHARD_LEDGER:-}" ]] \
    || shard_tool record --ledger "$STENCIL_SHARD_LEDGER" --job "$SLURM_JOB_ID" --rc "${rc:-1}" --campaign "$WORK/$RAW_ROOT/$CAMPAIGN"
  notify "fim do job, código ${rc:-1}: $(head -3 "$BACKUP/STATUS.txt" 2>/dev/null | tail -2 | paste -sd ' ' -)"
  [[ "${ORCH:-}" == */stencil-orch-* ]] && rm -rf "$ORCH"  # a extração da orquestração (o bloco já foi lido inteiro)
}
trap finish EXIT
finish_armed=1  # daqui em diante, finish registra o job no livro da cadeia, também num TERM

# ---------------- (3)-(5) sessão: controles, build, testes, acurácia e campanha ----------------
session=(environment/pcad_session.sh --design "$DESIGN" --platform "$PLATFORM" --full --no-error-limits
         --runner-arg --campaign-id --runner-arg "$CAMPAIGN" --runner-arg --output-root --runner-arg "$RAW_ROOT"
         --runner-arg --stop-file --runner-arg "$STOP")
# A sessão grava o próprio registro (session.log, controles, sonda) em $RAW_ROOT, com o mesmo formato de identificador.
export STENCIL_RAW_ROOT="$RAW_ROOT"
# Acurácia (DEC-039): o desenho unificado a mede dentro da campanha (run_experiment.py); os antigos, antes dela.
[[ "$RUNNER" != run_campaign.py ]] \
  || session+=(--before-campaign "python3 experiments/runner/accuracy_stage.py --set $SET --design $DESIGN --stop-file $STOP")
# Fim do job para o executor unificado, que não começa uma fase que não termine antes dele (DEC-039); o vigia do prazo
# também pede a parada. Se o job for prorrogado depois daqui, a parada vem antes do necessário, nunca depois.
# STENCIL_TIME_LIMIT_S limita o tempo usado deste job, contado do início deste script (por exemplo, uma coleta curta dentro de
# um salloc longo); o fim real do job continua valendo para o vigia do prazo e para a cópia final.
if left_s="$(bash "$TOOLS/slurm/job_time_left.sh" "$SLURM_JOB_ID" 2>/dev/null)"; then
  export STENCIL_JOB_END_EPOCH=$(( $(date +%s) + left_s ))
fi
if [[ "${STENCIL_TIME_LIMIT_S:-}" =~ ^[0-9]+$ ]]; then
  cap=$(( JOB_START_EPOCH + STENCIL_TIME_LIMIT_S ))
  if [[ -z "${STENCIL_JOB_END_EPOCH:-}" ]] || (( cap < STENCIL_JOB_END_EPOCH )); then
    export STENCIL_JOB_END_EPOCH="$cap"
    log "tempo deste job limitado a $STENCIL_TIME_LIMIT_S s desde o início (STENCIL_TIME_LIMIT_S)"
  fi
fi
# Cadeia de jobs (DEC-040, DEC-044): a sessão executa a sua linha da distribuição prévia, lida no livro por shards.py limit
# (ou a sobra da linha que o job anterior não terminou); as mensagens dizem a linha, a estimativa e o tempo útil do job.
if [[ -n "${STENCIL_SHARD_LEDGER:-}" ]]; then
  [[ -n "${STENCIL_JOB_END_EPOCH:-}" ]] || die "fim do job desconhecido: sem ele, o trecho da cadeia não pode ser decidido"
  # Só a saída padrão é o limite; as mensagens vão para um arquivo e depois para o registro deste job.
  limit_notes="$(mktemp)"
  until_step="$("${low[@]}" python3 "$TOOLS/slurm/shards.py" limit --ledger "$STENCIL_SHARD_LEDGER" \
                --campaign "$RAW_ROOT/$CAMPAIGN" --left-s $(( STENCIL_JOB_END_EPOCH - $(date +%s) )) --margin-s "$STOP_MARGIN_S" \
                2>"$limit_notes")"
  limit_rc=$?
  while IFS= read -r line; do log "cadeia: $line"; done <"$limit_notes"
  rm -f "$limit_notes"
  [[ "$limit_rc" != 0 || "$until_step" =~ ^(setup|evidence:[0-9]+|timed:[0-9]+)$ ]] \
    || die "limite inválido de shards.py limit: $until_step"
  case $limit_rc in
    0) session+=(--runner-arg --until --runner-arg "$until_step")
       log "trecho desta sessão: até a etapa $until_step" ;;
    3) log "nada pendente na campanha $CAMPAIGN: a sessão não começa"
       rc=0
       exit 0 ;;
    *) die "trecho desta sessão indefinido (shards.py limit)" ;;
  esac
fi
case "$LOCK_MODE" in
  fixed) session+=(--clock-mhz "$LOCK")
         # Verificação curta da trava em cada job (DEC-041, achado C2): as de maior potência já medidas pela campanha.
         if grep -q -- '--clock-quick-verify' environment/pcad_session.sh; then
           # Os pares da varredura da calibração desta campanha (DIFF-43), senão as medições dela.
           strata=none
           calib="$(ls -1t "$RAW_ROOT"/"$C7"-session-"$NODE"-*/clock_calibration.csv 2>/dev/null | head -n 1)"
           if [[ -n "$calib" ]]; then strata="$calib"
           elif [[ -f "$RAW_ROOT/$CAMPAIGN/runs.csv" ]]; then strata="$RAW_ROOT/$CAMPAIGN/runs.csv"; fi
           session+=(--clock-quick-verify "$strata")
         fi ;;
  verify) session+=(--clock-verify-mhz "$LOCK") ;;
  none) session+=(--no-clock-lock) ;;
esac
(( resume )) && session+=(--runner-arg --resume --runner-arg --retry-failed)
if (( resume )) && [[ -n "${STENCIL_RESUME_SKIP_TESTS:-}" ]] && grep -q -- '--skip-tests' environment/pcad_session.sh; then
  session+=(--skip-tests)
fi
session+=("${fragment_args[@]}")

ask_stop() {
  log "aviso $1: a campanha para entre duas linhas"
  { mkdir -p "$(dirname "$STOP")" && touch "$STOP"; } 2>/dev/null || log "ERRO: arquivo de parada $STOP não criado"
}
(( early_usr1 )) && ask_stop "USR1 (recebido antes da sessão)"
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
}
