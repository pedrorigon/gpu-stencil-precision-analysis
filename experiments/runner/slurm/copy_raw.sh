#!/usr/bin/env bash
# A cópia dos dados de uma execução do disco local do nó (scratch) para o /home (NFS), feita só no fim, para nenhuma E/S a
# mais disputar a máquina com as medições, e de modo que o job nunca termine com E/S em andamento, que deixa processos
# presos e tira o nó de serviço ("Kill task failed"; DEC-033). Vai só o que é texto e as amostras de campo, sem estados
# binários nem vídeos, num arquivo tar único (DEC-039): no /home, exportado com sync sobre HDD, cada arquivo criado custa
# uma gravação síncrona (cerca de 33 ms no smoke da tupi5), e as centenas de milhares de arquivos de uma campanha completa
# levariam horas; um só arquivo grava na velocidade do disco. A cópia só começa com tempo de sobra no job, espera a
# gravação de verdade (sync: no NFS, até o disco do frontend), confere o SHA-256 relido do destino e só então substitui
# a cópia anterior, que fica intacta se a nova falhar.
#
#   copy_raw.sh can-copy JOB MÍNIMO_S                código 1, com o motivo, se faltar menos que MÍNIMO_S para o fim do job
#   copy_raw.sh final ORIGEM ARQUIVO.tar MARCA RÓTULO [DIR...]
#       cópia final: tar no disco local, ao lado de ORIGEM; cópia para ARQUIVO.tar.new; sync no destino e em cada DIR;
#       conferência pelo SHA-256; ARQUIVO.tar.new vira ARQUIVO.tar, com ARQUIVO.tar.sha256; o resultado em MARCA, também
#       gravado com sync. Código 0 se a cópia está completa; 1 se incompleta ou não conferida.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# O que entra (o mesmo filtro da cópia arquivo por arquivo anterior): as amostras de campo (fields/) inteiras; fora delas,
# tudo menos estados binários (.bin) e vídeos (.mp4). Caminhos relativos a ORIGEM, em ordem fixa, separados por NUL.
members() {
  (cd "$1" && find . \( -type f -o -type l \) \( -path '*/fields/*' -o ! \( -name '*.bin' -o -name '*.mp4' \) \) -print0 \
    | LC_ALL=C sort -z)
}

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
    [[ $# -ge 5 ]] || { echo "uso: copy_raw.sh final ORIGEM ARQUIVO.tar MARCA RÓTULO [DIR...]" >&2; exit 2; }
    src="$2" archive="$3" mark="$4" label="$5"
    shift 5
    [[ -d "$src" ]] || { echo "origem inexistente: $src" >&2; exit 1; }
    dst_dir="$(dirname "$archive")" name="$(basename "$archive")"
    mkdir -p "$dst_dir" || exit 1
    staged="$(dirname "$(cd "$src" && pwd)")/.$name.local"  # no disco do nó, fora da própria ORIGEM
    new="$archive.new"
    rm -f "$staged" "$new"
    verdict=""
    count="$(members "$src" | tr -cd '\0' | wc -c)"
    if ! members "$src" | tar -C "$src" --null --no-recursion -T - -cf "$staged"; then
      verdict="INCOMPLETA (o tar dos dados no disco local falhou)"
    elif [[ "$(tar -tf "$staged" | wc -l)" != "$count" ]]; then
      verdict="INCOMPLETA (o tar local não tem os $count arquivos da origem)"
    fi
    if [[ -z "$verdict" ]]; then
      sum="$(sha256sum "$staged" | cut -d' ' -f1)"
      size="$(stat -c %s "$staged")"
      sync_failed=0
      cp "$staged" "$new" || verdict="INCOMPLETA (a cópia para $new falhou)"
      if [[ -z "$verdict" ]]; then
        sync -f "$new" || sync_failed=1
        for d in "$@"; do sync -f "$d" || sync_failed=1; done
        if (( sync_failed )); then
          verdict="INCOMPLETA (a gravação dos dados não foi confirmada: sync falhou)"
        elif [[ "$(sha256sum "$new" | cut -d' ' -f1)" != "$sum" ]]; then  # relido do destino
          verdict="INCOMPLETA (o arquivo no destino difere da origem: SHA-256)"
        elif ! mv -f "$new" "$archive" || ! echo "$sum  $name" >"$archive.sha256" || ! sync -f "$dst_dir"; then
          verdict="NÃO CONFERIDA (a troca para $archive ou o registro do SHA-256 não foi confirmado)"
        else
          verdict="completa ($name: $count arquivos, $(( (size + 1048575) / 1048576 )) MiB, SHA-256 $sum)"
        fi
      fi
    fi
    rm -f "$staged"
    [[ "$verdict" == completa* ]] || rm -f "$new"  # a cópia anterior, se houver, continua a valer
    echo "$(date -u +%FT%TZ) $label: cópia final $verdict" >"$mark" || exit 1
    if ! sync -f "$mark"; then
      echo "cópia final NÃO CONFERIDA: a gravação da marca $mark não foi confirmada" >&2
      exit 1
    fi
    echo "cópia final $verdict"
    [[ "$verdict" == completa* ]]
    ;;
  *)
    sed -n '2,15p' "$0"
    exit 2
    ;;
esac
