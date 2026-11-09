#!/usr/bin/env bash
# Segundos até o fim de um job do Slurm (negativo se já passou), pelo fim que o squeue informa (ex.: 2026-11-10T21:47:28,
# hora local). Relido a cada chamada, acompanha prorrogações. Código 1 se o fim for desconhecido: job sem limite, saída
# vazia, "Unknown" ou squeue indisponível. Usado por stop_at_deadline.sh e pelo fim de factorial.sbatch (DEC-033).
#
#   job_time_left.sh JOB
set -uo pipefail
job="${1:?uso: job_time_left.sh JOB}"
end="$(squeue -h -j "$job" -o %e 2>/dev/null | head -n 1 | tr -d ' ')"
[[ "$end" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$ ]] || exit 1
end_s="$(date -d "$end" +%s 2>/dev/null)" || exit 1
echo $(( end_s - $(date +%s) ))
