#!/usr/bin/env bash
# Sessão de medição num nó alocado do PCAD (DEC-021): aplica os controles permitidos (seção 6 da página do cluster,
# backend pcad de hpc_controls.sh), escolhe e verifica a trava de clock da GPU com a carga real, executa a campanha
# no contêiner e desfaz os controles ao terminar, também em erro ou interrupção. É o equivalente, sem root, de
# environment/isolated_session.sh: não há estados ociosos, SMT, interrupções, cgroups nem modo exclusivo, e o nó já é
# exclusivo do job.
#
# No nó, por acesso direto (ssh -J <frontend> <nó>; nada roda no frontend), dentro de um job Slurm do usuário:
#   export SLURM_JOB_ID=<job> STENCIL_CONTAINER=podman:<imagem> STENCIL_IMAGE_ARCHIVE=<arquivo.tar.gz>
#   environment/pcad_session.sh --platform experiments/platforms/pcad-<partição>.json [opções]
#
# Ordem: imagem, conferidas a arquitetura dela e a GPU no contêiner antes de qualquer controle; CPU na frequência base
# sem boost (e as opções --cpu-freq e --numa-balancing de controls.apply da plataforma); os controles exigidos, conferidos
# logo depois de aplicados (DEC-033); build e suíte de testes no contêiner; sonda de clock
# (experiments/runner/clock_probe.py) e trava verificada sob carga, tentando os clocks seguintes se não se sustentar;
# e, por experiments/runner/slurm/campaign.sbatch, diagnóstico de interferência, campanha (padrão: piloto,
# --select replicate=1; --full: o desenho inteiro) e limites de erro. A plataforma da sessão (common.py
# session_platform) exige os controles (política require), a trava (expect_sm_clock_mhz, o valor observado) e fixa as
# CPUs de medição; com controls.unsupported = "record" na plataforma, um controle que o nó não tem só é registrado.
# Registro em <raiz>/<commit7>-session-<nó>-<UTC>/ (raiz em STENCIL_RAW_ROOT, que factorial.sbatch define como results/raw
# nos desenhos v2; sem ela, data/raw/session_<nó>_<UTC>Z/ como antes): session.json, session.log, estado antes e depois,
# sonda, verificação e plataforma. A imagem do contêiner tem o arquivo conferido pelo SHA-256 (obrigatório) e o ID
# registrado; os contêineres levam o rótulo stencil.job=<job>, para o fim do job parar só os desta sessão (DEC-041).
#
# Opções:
#   --design CSV          desenho (padrão experiments/design/precision_study.csv)
#   --platform JSON       plataforma base (obrigatória)
#   --select COL=VAL      repassado ao runner (repetível; padrão replicate=1)
#   --full                o desenho inteiro (sem --select)
#   --no-error-limits     sem error_limits.py ao final
#   --no-clock-lock       sem trava de clock da GPU
#   --skip-tests          sem a suíte de testes: retomada de uma campanha cujos binários, congelados na primeira sessão,
#                         já passaram pela suíte neste nó (coleta fragmentada, DEC-040); o build continua sendo conferido
#   --clock-mhz M         trava já verificada nesta GPU (outra campanha a ser comparada com esta), sem nova sonda; o runner
#                         confere o clock em cada execução
#   --clock-quick-verify CSV  com --clock-mhz: verificação curta sob carga antes de medir (clock_probe.py --stratified:
#                         kernels Tensor Core e DP4A e as estratégias de maior potência nesse CSV; DEC-041, achado C2)
#   --clock-verify-mhz M  trava comum ao modelo de GPU (hardware comum, trava comum; DEC-033) ainda não sustentada nesta
#                         placa: aplicada e verificada sob carga antes de medir; se não se sustentar, a sessão para
#   --runner-arg ARG      repassado ao runner (repetível: um argumento por vez)
#   --before-campaign CMD comando executado no contêiner com a trava já aplicada, antes da campanha, com --build-dir no fim;
#                         se falhar, a sessão registra e continua
# STENCIL_LIMITS_WORKLOADS=a,b,c: os limites de erro rodam antes da campanha e só nesses workloads (a varredura de malhas
# tem workloads demais, e uma campanha longa pode acabar junto com o job; DEC-028).
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
design="experiments/design/precision_study.csv" platform=""
selects=() full=0 limits=1 clock_lock=1 fixed_clock="" verify_clock="" quick_verify="" runner_args=() before_campaign="" run_tests=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --design) design="$2"; shift 2 ;;
    --platform) platform="$2"; shift 2 ;;
    --select) selects+=(--select "$2"); shift 2 ;;
    --full) full=1; shift ;;
    --no-error-limits) limits=0; shift ;;
    --no-clock-lock) clock_lock=0; shift ;;
    --skip-tests) run_tests=0; shift ;;
    --clock-mhz) fixed_clock="$2"; shift 2 ;;
    --clock-verify-mhz) verify_clock="$2"; shift 2 ;;
    --clock-quick-verify) quick_verify="$2"; shift 2 ;;
    --runner-arg) runner_args+=("$2"); shift 2 ;;
    --before-campaign) before_campaign="$2"; shift 2 ;;
    -h|--help) awk 'NR > 1 && !/^#/ {exit} NR > 1' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done
(( full )) && selects=()
(( full )) || (( ${#selects[@]} )) || selects=(--select replicate=1)

die() { echo "ERRO: $*" >&2; exit 1; }
log() { echo "[$(date -u +%H:%M:%S)] $*"; }
cd "$repo" || die "repositório inacessível: $repo"
source environment/reprohpc_runtime.sh
stencil_reprohpc_runtime || die "cannot initialize the pinned ReproHPC worker"

# ---------------- verificações (nada é alterado antes delas) ----------------
[[ -f "$design" && -f "$platform" ]] || die "desenho ou plataforma inexistente: $design, ${platform:-(--platform)}"
command -v gpu_control >/dev/null 2>&1 || die "gpu_control não encontrado: isto não é um nó do PCAD
(máquina própria: environment/isolated_session.sh)"
[[ -n "${SLURM_JOB_ID:-}" ]] || die "defina SLURM_JOB_ID, o job que mantém este nó: gpu_control só funciona dentro de um job"
node="$(hostname -s)"
[[ "$(squeue -h -j "$SLURM_JOB_ID" -t R -o %N 2>/dev/null)" == *"$node"* ]] || die "o job $SLURM_JOB_ID não está rodando em $node"
[[ "${STENCIL_CONTAINER:-}" == podman:* ]] || die "defina STENCIL_CONTAINER=podman:<imagem> (environment/README.md §4.5)"
image="${STENCIL_CONTAINER#podman:}"
# Uma sessão por vez. O descritor 9 é fechado para o podman, cujo processo de pausa continua vivo depois da sessão
# e manteria a trava. Caminho fixo do nó (DEC-041, achado R6): o TMPDIR de um job pode ser só dele, e duas sessões (um
# salloc e um sbatch, por exemplo) não se veriam.
exec 9>"/tmp/stencil-pcad-session-$(id -u).lock" || die "não foi possível abrir a trava da sessão"
flock -n 9 || die "outra sessão já está em andamento neste nó"
changes="$(git status --porcelain --untracked-files=all -- . ':(exclude)data' ':(exclude)results')"
[[ -z "$changes" ]] || die "árvore com alterações não registradas (a campanha exige árvore limpa):
$changes"
apps="$(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader 2>/dev/null)"
[[ -z "$apps" ]] || die "outros processos de computação na GPU: $apps"
export SLURM_JOB_PARTITION="${SLURM_JOB_PARTITION:-$(squeue -h -j "$SLURM_JOB_ID" -o %P 2>/dev/null)}"

stamp="$(date -u +%Y%m%dT%H%M%S)"
raw_root="${STENCIL_RAW_ROOT:-data/raw}"
if [[ "$raw_root" == data/raw ]]; then
  session="$raw_root/session_${node}_${stamp}Z"
else
  session="$raw_root/$(git rev-parse --short=7 HEAD)-session-${node}-${stamp}Z"
fi
mkdir -p "$session" || die "não foi possível criar $session"
# O tee ignora HUP, INT e TERM: o registro segue até o fim da restauração mesmo se a conexão cair.
exec > >(trap '' HUP INT TERM; exec tee -a "$session/session.log") 2>&1
log "sessão em $node, job $SLURM_JOB_ID, imagem $image; registro em $session"
log "desenho $design, plataforma base $platform, seleção: ${selects[*]:-desenho inteiro}"
before_dirs="$(ls -1 "$raw_root")"
environment/hpc_controls.sh status >"$session/controls_before.txt"

# ---------------- restauração (sempre, em ordem inversa) ----------------
restored=0
restore() {
  (( restored )) && return
  restored=1
  log "restaurando os controles"
  [[ -f "$session/clock.state" ]] && environment/hpc_controls.sh restore --state "$session/clock.state"
  [[ -f "$session/base.state" ]] && environment/hpc_controls.sh restore --state "$session/base.state"
  environment/hpc_controls.sh status >"$session/controls_after.txt"
  log "controles restaurados (antes e depois: $session/controls_before.txt e controls_after.txt)"
}
trap restore EXIT
trap 'log "interrompido"; exit 130' INT TERM
trap 'log "interrompido: a conexão desta sessão caiu (SIGHUP)"; exit 129' HUP

in_container() {
  podman run --rm --label "stencil.job=${SLURM_JOB_ID:-none}" --device nvidia.com/gpu=all --hostname "$node" \
    -v "$PWD:/work" -w /work "${reprohpc_podman_args[@]}" -e SLURM_JOB_ID -e SLURM_JOB_PARTITION -e STENCIL_IMAGE_ID "$image" "$@" 9>&-
}
json_get() { python3 -c 'import json, sys; v = json.load(open(sys.argv[1])).get(sys.argv[2]); print("" if v is None else (",".join(map(str, v)) if isinstance(v, list) else v))' "$1" "$2"; }

# ---------------- imagem (antes de qualquer controle: uma imagem de outra arquitetura para a sessão aqui) ----------------
if ! podman image exists "$image"; then
  archive="${STENCIL_IMAGE_ARCHIVE:?imagem $image ausente neste nó: defina STENCIL_IMAGE_ARCHIVE}"
  # Conferência obrigatória (DEC-041, achado P2): sem o SHA-256 ao lado, não há como saber se o arquivo está inteiro.
  [[ -f "$archive.sha256" ]] || die "imagem sem $archive.sha256: a conferência do arquivo é obrigatória (environment/build_image.sh o grava)"
  (cd "$(dirname "$archive")" && sha256sum -c "$(basename "$archive").sha256") || die "imagem corrompida: $archive"
  log "carregando a imagem de $archive"
  # Descomprimido antes: o podman 4.3 do PCAD recusa ler este .tar.gz diretamente (DIFF-26).
  gzip -dcf "$archive" | podman load 9>&- || die "podman load falhou"
fi
image_arch="$(podman image inspect --format '{{.Architecture}}' "$image" 2>/dev/null)"
# ID da imagem (achado P2): registrado na sessão e na campanha, que recusa retomar com outra imagem.
STENCIL_IMAGE_ID="$(podman image inspect --format '{{.Id}}' "$image" 2>/dev/null)"
export STENCIL_IMAGE_ID
[[ -n "$STENCIL_IMAGE_ID" ]] || die "ID da imagem $image indisponível (podman image inspect)"
case "$(uname -m)" in x86_64) node_arch=amd64 ;; aarch64) node_arch=arm64 ;; *) node_arch="$(uname -m)" ;; esac
[[ -z "$image_arch" || "$image_arch" == "$node_arch" ]] || die "a imagem $image é $image_arch, e este nó é $(uname -m)" \
  "($node_arch): carregue a imagem desta arquitetura (environment/README.md §4.6)"
in_container nvidia-smi -L >/dev/null 2>&1 || die "GPU inacessível no contêiner (CDI: --device nvidia.com/gpu=all)"
log "imagem $image (${image_arch:-arquitetura não informada}; ID ${STENCIL_IMAGE_ID:0:19}), GPU visível no contêiner"

# ---------------- CPU ----------------
mapfile -t cpu_extra < <(python3 experiments/runner/common.py session-apply "$platform" | grep -v '^$')
log "CPU: governor performance, boost desligado, frequência base fixa${cpu_extra[*]:+; da plataforma: ${cpu_extra[*]}}"
environment/hpc_controls.sh apply --state "$session/base.state" --cpu-freq base "${cpu_extra[@]}" || log "  aviso: algum controle de CPU falhou (a plataforma da sessão os exige)"
cpus="$(python3 experiments/runner/common.py resolve-cpus "$platform")"
log "CPUs de medição: ${cpus:-sem fixação}"

# ---------------- build e testes ----------------
log "build$( (( run_tests )) && echo ' e suíte de testes') no contêiner"
build="$(in_container bash -c 'environment/build.sh | tail -n 1' | tail -n 1)"
build="${build#/work/}"
[[ -d "$build" ]] || die "build falhou"
if (( run_tests )); then
  in_container bash -c "cd $build && ctest --output-on-failure" || die "suíte de testes falhou"
  # Binários testados (DEC-041, achado P1): o SHA-256 de cada executável deste build, logo depois da suíte; o executor o
  # confere com os binários que congela para a campanha, que são os medidos.
  (cd "$build" && find . -maxdepth 2 -type f \( -name hotspot3d -o -name fletcher_CUDA -o -name stencil_compare \) \
     -exec sha256sum {} + | sort -k2) >"$session/tested_binaries.sha256" || die "SHA-256 dos binários testados"
  export STENCIL_TESTED_BINARIES="$session/tested_binaries.sha256"
else
  log "suíte de testes não repetida (--skip-tests): os binários congelados da campanha passaram por ela na primeira sessão"
fi

# ---------------- plataforma da sessão, sonda e trava de clock ----------------
make_platform() {  # controles exigidos, CPUs de medição e trava observada (ou null): common.py session_platform
  python3 experiments/runner/common.py session-platform "$platform" "$session/platform.json" "$cpus" "$1" \
    || die "plataforma da sessão não gerada"
}
probe() {  # sonda de clock (sem trava, ou verificação com --expect-clock)
  in_container python3 experiments/runner/clock_probe.py --build-dir "$build" --design "$design" \
    --platform "$session/platform.json" --output-root "$session" "$@"
}

observed="" lock_note="sem trava (--no-clock-lock)"
make_platform ""
# Os controles exigidos são conferidos já, e não só pelo runner da campanha de desempenho, que vem depois da acurácia
# (horas): um controle que este nó não aceita encerra a sessão aqui, com os controles restaurados (DEC-033).
mismatch="$(python3 experiments/runner/common.py check-controls "$session/platform.json")" \
  || die "controles fora do esperado, exigidos pela sessão: $(echo "$mismatch" | paste -sd ';' -)"
absent="$(python3 -c 'import json, sys; print(", ".join(json.load(open(sys.argv[1]))["controls"].get("unsupported_not_required", [])))' \
          "$session/platform.json")"
[[ -z "$absent" ]] || log "controles que este nó não tem, nem equivalentes: $absent (documentados, não exigidos; DEC-033)"
if [[ -n "$fixed_clock" ]]; then
  if environment/hpc_controls.sh apply --state "$session/clock.state" --no-cpu --gpu-clock-mhz "$fixed_clock"; then
    observed="$fixed_clock"
    lock_note="trava de $fixed_clock MHz já verificada nesta GPU (--clock-mhz)"
  else
    die "trava de $fixed_clock MHz recusada"
  fi
  if [[ -n "$quick_verify" ]]; then
    log "verificação curta da trava de $fixed_clock MHz sob carga: kernels Tensor Core e DP4A e as de maior potência ($quick_verify)"
    probe --campaign-id clock_verify_quick --expect-clock "$fixed_clock" --stratified "$quick_verify" --repetitions 1 \
      || die "a trava de $fixed_clock MHz não se sustentou na verificação curta ($session/clock_verify_quick/probe.csv)"
    lock_note="$lock_note; verificação curta sob carga confirmada"
  fi
elif [[ -n "$verify_clock" ]]; then
  # Trava comum ao modelo de GPU (DEC-033): a mesma dos outros nós com esta placa, verificada nesta antes de medir.
  log "trava comum de $verify_clock MHz (mesmo modelo de GPU): verificação sob carga nesta placa antes de medir"
  environment/hpc_controls.sh apply --state "$session/clock.state" --no-cpu --gpu-clock-mhz "$verify_clock" \
    || die "trava comum de $verify_clock MHz recusada nesta GPU"
  probe --campaign-id clock_verify_common --expect-clock "$verify_clock" --repetitions 1 \
    || die "a trava comum de $verify_clock MHz não se sustentou nesta GPU ($session/clock_verify_common/probe.csv)." \
           "Para medir com a trava mais alta estável desta placa (própria, registrada): STENCIL_CLOCK_MHZ=0. Para manter" \
           "uma trava comum: baixá-la para todo o modelo em site.gpu_lock_mhz da plataforma (DEC-033)"
  observed="$(json_get "$session/clock_verify_common/result.json" observed_mhz)"
  lock_note="trava comum de $verify_clock MHz verificada nesta GPU ($observed MHz constantes sob carga)"
  log "clock da GPU: $lock_note"
elif (( clock_lock )); then
  # Calibração da trava (DEC-041, DIFF-43), o mesmo procedimento em todo modelo de GPU, com cache por nó e configuração:
  # (0) se o cache (~/stencil-locks, common.lock_cache_*) tem a trava estável deste nó para esta configuração (GPU, driver,
  # limite de potência, código dos kernels, imagem, catálogo, cargas de calibração do desenho e receita), ela é aplicada e
  # passa pela verificação curta;
  # (1) senão, varredura sem trava de todas as estratégias ativas nas cargas de calibração do desenho (no completo, as de
  # maior potência; common.calibration_workloads), regiões de 2 s; trava
  # sugerida = maior clock aceito abaixo do menor sustentado, com folga; (2) verificação nessa trava, com aquecimento de
  # 30 s e regiões de 5 s, dos pares que limitaram ou chegaram perto do limite e dos kernels Tensor Core e DP4A; se não se
  # sustentar, um degrau abaixo (até quatro). A trava verificada vai para o cache. Sem trava verificada, a sessão para.
  device="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("device", 0))' "$platform")"
  calibration=""
  apply_lock() {  # trava gráfica (e de memória, se aceita) em $1 MHz, memória $2; $3 = rótulo do estado restaurado
    if [[ -n "$2" && "$2" != - ]] && environment/hpc_controls.sh apply --state "$session/clock.state" --no-cpu \
         --gpu-clock-mhz "$1" --gpu-mem-clock-mhz "$2"; then
      return 0
    fi
    if [[ -n "$2" && "$2" != - ]]; then
      # O gpu_control recusa memória acima de 4000 MHz, embora a própria ajuda liste clocks maiores (DIFF-28).
      log "  trava de memória recusada: só a gráfica (a memória fica no governor; sob carga, o clock máximo)"
      [[ -f "$session/clock.state" ]] && environment/hpc_controls.sh restore --state "$session/clock.state" \
        && mv "$session/clock.state.restored" "$session/clock.state.memfail$3"
    fi
    environment/hpc_controls.sh apply --state "$session/clock.state" --no-cpu --gpu-clock-mhz "$1" && return 0
    [[ -f "$session/clock.state" ]] && environment/hpc_controls.sh restore --state "$session/clock.state" \
      && mv "$session/clock.state.restored" "$session/clock.state.fail$3"
    return 1
  }
  release_lock() {
    environment/hpc_controls.sh restore --state "$session/clock.state" && mv "$session/clock.state.restored" "$session/clock.state.$1"
  }
  cached="$(python3 experiments/runner/common.py lock-get "$node" --device "$device" --design "$design" 2>/dev/null)"
  if [[ -n "$cached" ]]; then
    read -r c_lock c_mem c_csv <<<"$cached"
    log "trava em cache para este nó e esta configuração: $c_lock MHz; verificação curta sob carga antes de medir"
    strata=none
    if [[ -f "$c_csv" ]]; then cp -f "$c_csv" "$session/clock_calibration.csv" && strata="$session/clock_calibration.csv"; fi
    if apply_lock "$c_lock" "$c_mem" cached && probe --campaign-id clock_verify_cached --expect-clock "$c_lock" \
         --stratified "$strata" --repetitions 1; then
      observed="$(json_get "$session/clock_verify_cached/result.json" observed_mhz)"
      calibration="\"$c_lock: cache, sustentada\""
      lock_note="trava de $c_lock MHz do cache deste nó (mesma configuração), verificada sob carga ($observed MHz constantes)"
    else
      calibration="\"$c_lock: cache, não sustentada\""
      log "  a trava do cache não se sustentou: nova calibração"
      [[ -f "$session/clock.state" ]] && release_lock cached
    fi
  fi
  if [[ -z "$observed" ]]; then
    log "calibração da trava: varredura sem trava, todas as estratégias ativas nas cargas de calibração do desenho (clock_probe.py)"
    probe --campaign-id clock_probe --repetitions 1 --min-region-s 2
    [[ -f "$session/clock_probe/result.json" ]] || die "calibração da trava: a varredura não produziu resultado ($session/clock_probe)"
    suggested="$(json_get "$session/clock_probe/result.json" lock_mhz)"
    mem="$(json_get "$session/clock_probe/result.json" memory_clock_mhz)"
    next="$(json_get "$session/clock_probe/result.json" next_lower_mhz)"
    [[ -n "$suggested" ]] || die "calibração da trava: a varredura não sugeriu clock ($session/clock_probe/result.json)"
    cp -f "$session/clock_probe/probe.csv" "$session/clock_calibration.csv"
    n=0
    for candidate in $suggested $(echo "$next" | tr ',' ' ' | cut -d' ' -f1-4); do
      n=$((n + 1))
      log "trava de clock, tentativa $n: gráfico $candidate MHz, memória $mem MHz"
      if ! apply_lock "$candidate" "$mem" "$n"; then
        calibration+="${calibration:+,}\"$candidate: recusada\""
        continue
      fi
      if probe --campaign-id "clock_verify_$n" --expect-clock "$candidate" --stratified "$session/clock_calibration.csv" \
           --top-power 8 --min-region-s 5 --soak-s 30 --repetitions 1; then
        observed="$(json_get "$session/clock_verify_$n/result.json" observed_mhz)"
        calibration+="${calibration:+,}\"$candidate: sustentada\""
        lock_note="trava de $candidate MHz calibrada nesta sessão: verificada na tentativa $n ($observed MHz constantes sob carga)"
        saved="$(python3 experiments/runner/common.py lock-put "$node" "$candidate" "$mem" "$session/clock_calibration.csv" \
                 "$session" --device "$device" --design "$design" 2>/dev/null)"
        log "  trava no cache: ${saved:-não gravada (identidade incompleta do nó ou da configuração)}"
        break
      fi
      calibration+="${calibration:+,}\"$candidate: não sustentada\""
      release_lock "attempt$n"
    done
  fi
  [[ -n "$observed" ]] || die "calibração da trava: nenhum candidato se sustentou sob carga ($session/clock_verify_*):" \
                              "a sessão para sem medir"
  log "clock da GPU: $lock_note"
fi
make_platform "$observed"

# ---------------- campanha ----------------
if (( limits )) && [[ -n "${STENCIL_LIMITS_WORKLOADS:-}" ]]; then
  log "limites de erro antes da campanha: $STENCIL_LIMITS_WORKLOADS"
  IFS=, read -r -a limit_ids <<<"$STENCIL_LIMITS_WORKLOADS"
  limit_args=()
  for w in "${limit_ids[@]}"; do limit_args+=(--workload-id "$w"); done
  in_container python3 experiments/runner/error_limits.py --build-dir "$build" "${limit_args[@]}" || log "  aviso: limites de erro falharam"
  limits=0
fi
if [[ -n "$before_campaign" ]]; then
  log "antes da campanha: $before_campaign"
  in_container bash -c "$before_campaign --build-dir $build" || log "  aviso: a etapa antes da campanha terminou com falha; ver o relatório dela"
fi
log "campanha: diagnóstico, ${selects[*]:-desenho inteiro}, limites de erro: $limits"
STENCIL_ERROR_LIMITS=$limits STENCIL_SKIP_TESTS=1 bash experiments/runner/slurm/campaign.sbatch \
  "$design" "$session/platform.json" "${selects[@]}" "${runner_args[@]}" 9>&-
campaign_rc=$?
log "campanha: código $campaign_rc"

created="$(comm -13 <(echo "$before_dirs" | sort) <(ls -1 "$raw_root" | sort) | grep -v -e "^session_" -e "-session-" | paste -sd, -)"
# Orquestração desta sessão (achado P3): o SHA-256 dos scripts que ela executou.
orchestration="$(sha256sum environment/pcad_session.sh environment/hpc_controls.sh experiments/runner/slurm/campaign.sbatch \
                 experiments/runner/common.py experiments/runner/clock_probe.py 2>/dev/null | awk '{printf "%s\"%s\": \"%s\"", (NR > 1 ? ", " : ""), $2, $1}')"
python3 - "$session/session.json" <<PY
import json, sys
json.dump({"host": "$node", "arch": "$(uname -m)", "image_arch": "$image_arch" or None,
           "slurm_job_id": "$SLURM_JOB_ID", "partition": "$SLURM_JOB_PARTITION", "image": "$image",
           "image_id": "$STENCIL_IMAGE_ID" or None, "orchestration_sha256": {$orchestration},
           "commit": "$(git rev-parse HEAD)",
           "started_utc": "$stamp", "ended_utc": "$(date -u +%Y%m%dT%H%M%S)", "design": "$design",
           "base_platform": "$platform", "selection": "${selects[*]}", "measured_cpus": "$cpus",
           "gpu_clock_lock_mhz": int("$observed") if "$observed" else None, "gpu_clock_note": "$lock_note",
           "clock_calibration": [${calibration:-}],
           "campaign_exit_code": $campaign_rc, "created_dirs": [d for d in "$created".split(",") if d]},
          open(sys.argv[1], "w"), indent=2, ensure_ascii=False)
PY
exit "$campaign_rc"
