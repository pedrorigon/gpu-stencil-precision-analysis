#!/usr/bin/env bash
# A cópia dos dados de uma execução do disco local do nó (scratch) para o /home (NFS), feita só no fim, para nenhuma E/S a
# mais disputar a máquina com as medições, e de modo que o job nunca termine com E/S em andamento, que deixa processos
# presos e tira o nó de serviço ("Kill task failed"; DEC-033). Vai só o que é texto e as amostras de campo, sem estados
# binários nem vídeos. A cópia só começa com tempo de sobra no job, espera a gravação de verdade (sync: no NFS do /home,
# exportado com sync, até o disco do frontend) e confere, arquivo por arquivo, que nada ficou diferente da origem.
#
#   copy_raw.sh can-copy JOB MÍNIMO_S                código 1, com o motivo, se faltar menos que MÍNIMO_S para o fim do job
#   copy_raw.sh final ORIGEM DESTINO MARCA RÓTULO [DIR...]
#       cópia final: rsync; sync no destino e em cada DIR; conferência; o resultado em MARCA, também gravado com sync.
#       Código 0 se a cópia está completa; 1 se incompleta ou não conferida.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FILTERS=(--include='**/fields/***' --exclude='*.bin' --exclude='*.mp4')

case "${1:-}" in
  can-copy)
    [[ $# -eq 3 ]] || { echo "uso: copy_raw.sh can-copy JOB MÍNIMO_S" >&2; exit 2; }
    # Fim do job desconhecido (sem limite, squeue indisponível): a cópia pode começar.
    if left="$(bash "$here/job_time_left.sh" "$2")" && (( left < $3 )); then
      echo "faltam só $left s para o fim do job"
      exit 1
    fi
    ;;
  final)
    [[ $# -ge 5 ]] || { echo "uso: copy_raw.sh final ORIGEM DESTINO MARCA RÓTULO [DIR...]" >&2; exit 2; }
    src="$2" dst="$3" mark="$4" label="$5"
    shift 5
    mkdir -p "$dst" || exit 1
    rsync -a "${FILTERS[@]}" "$src/" "$dst/"
    rc=$?
    sync_failed=0
    sync -f "$dst" || sync_failed=1
    for d in "$@"; do sync -f "$d" || sync_failed=1; done
    # Só arquivos contam (linhas ">f", "cf", ".f"...); diretórios não.
    if listing="$(rsync -a --checksum --dry-run --itemize-changes "${FILTERS[@]}" "$src/" "$dst/" 2>&1)"; then
      differ="$(grep -c -E '^[<>ch.]f' <<<"$listing")"
    else
      differ="?"
    fi
    if (( sync_failed )); then
      verdict="INCOMPLETA (a gravação dos dados não foi confirmada: sync falhou)"
    elif [[ "$differ" == 0 && $rc -eq 0 ]]; then
      verdict="completa"
    elif [[ "$differ" == "?" ]]; then
      verdict="NÃO CONFERIDA (o rsync de conferência falhou: $(head -c 200 <<<"$listing"))"
    elif [[ "$differ" == 1 ]]; then
      verdict="INCOMPLETA (rsync terminou com código $rc; 1 arquivo difere da origem)"
    else
      verdict="INCOMPLETA (rsync terminou com código $rc; $differ arquivos diferem da origem)"
    fi
    echo "$(date -u +%FT%TZ) $label: cópia final $verdict" >"$mark" || exit 1
    if ! sync -f "$mark"; then
      echo "cópia final NÃO CONFERIDA: a gravação da marca $mark não foi confirmada" >&2
      exit 1
    fi
    echo "cópia final $verdict"
    [[ "$verdict" == completa ]]
    ;;
  *)
    sed -n '2,11p' "$0"
    exit 2
    ;;
esac
