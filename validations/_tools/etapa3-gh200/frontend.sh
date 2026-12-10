#!/usr/bin/env bash
# Etapa 3, fatorial do Fletcher na GH200 (hydra, Lyon): script do job OAR passivo de implantação, executado no frontend.
# Implanta o Ubuntu da Grace Hopper nos nós do job (Kadeploy, imagem e versão da validação de 26/11), provisiona Podman e
# CDI como root (provision-ubuntugh.sh) e dispara node.sh em cada nó implantado, com a parte k/n dos blocos e o prazo
# do job. Classe automation_validation_only (segunda arquitetura, descritiva; DEC-102).
# Uso (oarsub): bash STAGE/frontend.sh [REVISION|-] [BLOCKS_TOTAL] [MAX_ROWS] [factorial|fidelity] [ONLY]
# (MAX_ROWS > 0: ensaio com poucas linhas; fidelity: fidelidade do Fletcher só nas estratégias ONLY, separadas por vírgula)
# Com REVISION "-" ou omitida, a revisão vem de STAGE/REVISION, lida no início do job: uma reserva antecipada usa a
# revisão preparada até a hora em que começa.
set -euo pipefail
umask 077
stage=$(cd "$(dirname "$0")" && pwd)
revision=${1:--} total_blocks=${2:-16} max_rows=${3:-0} mode=${4:-factorial} only=${5:-}
[[ $mode = factorial || ( $mode = fidelity && -n $only ) ]]
if [[ $revision = - ]]; then revision=$(cat "$stage/REVISION"); fi
[[ $revision =~ ^[0-9a-f]{40}$ ]]
test -n "${OAR_JOB_ID:-}"
nodes_file=${OAR_NODEFILE:-${OAR_FILE_NODES:-}}
run="$stage/run-$OAR_JOB_ID"
mkdir -p "$run"
log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >> "$run/frontend.log"; }
oarstat -fj "$OAR_JOB_ID" > "$run/oar-job.txt"
oarstat -J -j "$OAR_JOB_ID" > "$run/oar-job.json"
deadline=$(python3 - "$run/oar-job.json" "$OAR_JOB_ID" <<'PY'
import json, sys
job = json.load(open(sys.argv[1]))[sys.argv[2]]
print(int(job["start_time"]) + int(job["walltime"]) - 1500)  # 25 min para fechar, conferir e copiar
PY
)
mapfile -t nodes < <(sort -u "$nodes_file")
log "job $OAR_JOB_ID nodes ${nodes[*]} deadline $deadline revision $revision mode $mode only $only"
args=()
for node in "${nodes[@]}"; do args+=(-m "$node"); done
kadeploy3 ubuntugh2404-big -u deploy --env-version 2025030615 "${args[@]}" -k -o "$run/deployed-ok.txt" \
    -n "$run/deployed-ko.txt" > "$run/kadeploy.log" 2>&1 || log "kadeploy exit $?"
mapfile -t ok < <(sort -u "$run/deployed-ok.txt" 2>/dev/null)
log "deployed ${ok[*]}"
test "${#ok[@]}" -ge 1
# Chaves dos nós recém-implantados, guardadas para este job (primeiro uso, dentro da rede do Grid'5000).
for node in "${ok[@]}"; do ssh-keyscan -t ed25519 "$node" >> "$run/known_hosts" 2>> "$run/keyscan.log"; done
ssh_opts=(-T -o BatchMode=yes -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$run/known_hosts" -o ConnectTimeout=20
          -o ServerAliveInterval=30 -o ServerAliveCountMax=20)
for node in "${ok[@]}"; do
    ssh "${ssh_opts[@]}" "root@$node" bash -s -- "$USER" < "$stage/provision-ubuntugh.sh" > "$run/provision-$node.log" 2>&1 &
done
wait || true
ready=()
for node in "${ok[@]}"; do
    if grep -q "nvidia.com/gpu" "$run/provision-$node.log"; then ready+=("$node"); else log "provision failed on $node"; fi
done
log "ready ${ready[*]}"
n=${#ready[@]}
test "$n" -ge 1
blocks=$(( (total_blocks + n - 1) / n ))
i=0
for node in "${ready[@]}"; do
    i=$((i + 1))
    ssh "${ssh_opts[@]}" "$USER@$node" bash -s -- "$stage" "$run" "$i/$n" "$blocks" "$deadline" "$revision" "$max_rows" \
        "$mode" "$only" < "$stage/node.sh" > "$run/node-$node.log" 2>&1 &
done
wait || true
log "nodes finished"
log "done"
# O manifesto é a última escrita do job, para cobrir o frontend.log já completo (como no node.sh).
(cd "$run" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$run/MANIFEST.sha256"
