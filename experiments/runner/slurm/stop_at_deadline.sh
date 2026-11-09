#!/usr/bin/env bash
# Pede a parada da campanha quando faltar MARGEM segundos para o fim do job (DEC-033): cria o arquivo de parada, que o
# runner e accuracy_stage.py consultam entre duas linhas ou etapas. Não depende de como a sessão foi iniciada (sbatch,
# srun ou à mão dentro de um salloc), ao contrário do aviso USR1 do sbatch, e acompanha prorrogações do job, porque
# relê o fim a cada consulta. Termina ao criar o arquivo (ou ao receber TERM).
#
#   stop_at_deadline.sh JOB ARQUIVO_DE_PARADA [MARGEM_S=1500] [INTERVALO_S=120]
set -uo pipefail
job="${1:?uso: stop_at_deadline.sh JOB ARQUIVO_DE_PARADA [MARGEM_S] [INTERVALO_S]}"
stop="${2:?uso: stop_at_deadline.sh JOB ARQUIVO_DE_PARADA [MARGEM_S] [INTERVALO_S]}"
margin="${3:-1500}"
poll="${4:-120}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

sleeper=""
trap '[[ -n "$sleeper" ]] && kill "$sleeper" 2>/dev/null; exit 0' TERM INT
while :; do
  # Só um fim conhecido (job_time_left.sh) pede a parada: saída vazia, "Unknown" ou falha do squeue não contam.
  if left="$(bash "$here/job_time_left.sh" "$job")" && (( left <= margin )); then
    if [[ ! -e "$stop" ]]; then
      touch "$stop" && echo "[$(date '+%F %T')] faltam $left s para o fim do job $job: parada pedida entre duas linhas"
    fi
    exit 0
  fi
  sleep "$poll" >/dev/null 2>&1 &
  sleeper=$!
  wait "$sleeper"
done
