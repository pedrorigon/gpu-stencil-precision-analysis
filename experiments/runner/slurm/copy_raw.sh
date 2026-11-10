#!/usr/bin/env bash
# A cópia dos dados de uma execução do disco local do nó (scratch) para o /home (NFS), feita só no fim, para nenhuma E/S a
# mais disputar a máquina com as medições, e de modo que o job nunca termine com E/S em andamento, que deixa processos
# presos e tira o nó de serviço ("Kill task failed"; DEC-033). Vai só o que é texto e as amostras de campo, sem estados
# binários nem vídeos, num arquivo tar único (DEC-039): no /home, exportado com sync sobre HDD, cada arquivo criado custa
# uma gravação síncrona (cerca de 33 ms no smoke da tupi5), e as centenas de milhares de arquivos de uma campanha completa
# levariam horas; um só arquivo grava na velocidade da rede e do disco (11 MB/s medidos da tupi5 até o /home). A cópia só
# começa com tempo de sobra no job, espera a gravação de verdade (sync: no NFS, até o disco do frontend), confere o SHA-256
# relido pelo cliente NFS (que pode vir do cache dele; quem garante o disco do frontend é o sync) e só então substitui a
# cópia anterior, que fica intacta se a nova falhar.
# Estados de campo grandes (acima de STENCIL_COPY_MAX_FIELD_MIB, 256 MiB por padrão; decisão do usuário, DEC-039), como os
# estados finais completos da fase de passos fixos, ficam só no disco do nó: o tar leva LEFT_ON_NODE.sha256, com o SHA-256
# de cada um (sha256sum -c, na ORIGEM, confere os que ficaram), e uma cópia dessa lista vai para o lado de ARQUIVO.tar.
#
#   copy_raw.sh can-copy JOB MÍNIMO_S                código 1, com o motivo, se faltar menos que MÍNIMO_S para o fim do job
#   copy_raw.sh final ORIGEM ARQUIVO.tar MARCA RÓTULO [DIR...]
#       cópia final: tar no disco local, ao lado de ORIGEM; cópia para ARQUIVO.tar.new; sync no destino e em cada DIR;
#       conferência pelo SHA-256; ARQUIVO.tar.new vira ARQUIVO.tar, com ARQUIVO.tar.sha256; o resultado em MARCA, também
#       gravado com sync. Código 0 se a cópia está completa; 1 se incompleta ou não conferida.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

max_field=$(( ${STENCIL_COPY_MAX_FIELD_MIB:-256} * 1048576 ))
# O que entra (o mesmo filtro da cópia arquivo por arquivo anterior): as amostras de campo (fields/), menos as acima do
# limite; fora delas, tudo menos estados binários (.bin) e vídeos (.mp4). Caminhos relativos a ORIGEM, em ordem fixa,
# separados por NUL.
members() {
  (cd "$1" && find . \( -type f -o -type l \) \( -path '*/fields/*' -o ! \( -name '*.bin' -o -name '*.mp4' \) \) \
    ! \( -type f -path '*/fields/*' -size +"${max_field}c" \) -print0 | LC_ALL=C sort -z)
}
left_on_node() {  # os estados de campo acima do limite, que ficam só no disco do nó
  (cd "$1" && find . -type f -path '*/fields/*' -size +"${max_field}c" -print0 | LC_ALL=C sort -z)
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
    manifest="$src/LEFT_ON_NODE.sha256"  # dentro da ORIGEM: vai no tar e fica no nó
    if ! left_on_node "$src" | (cd "$src" && xargs -0 -r sha256sum) >"$manifest.tmp" || ! mv -f "$manifest.tmp" "$manifest"; then
      verdict="INCOMPLETA (a lista dos estados que ficam no nó não foi gravada)"
    fi
    n_left="$(wc -l <"$manifest" 2>/dev/null || echo 0)"
    left_bytes="$(left_on_node "$src" | (cd "$src" && xargs -0 -r stat -c %s) | awk '{s += $1} END {print s + 0}')"
    left_note=""
    (( n_left > 0 )) && left_note="; no nó, fora da cópia: $n_left estados de campo acima de $(( max_field / 1048576 )) MiB, \
$(( (left_bytes + 1073741823) / 1073741824 )) GiB, em LEFT_ON_NODE.sha256"
    count="$(members "$src" | tr -cd '\0' | wc -c)"
    if [[ -n "$verdict" ]]; then
      :
    elif ! members "$src" | tar -C "$src" --null --no-recursion -T - -cf "$staged"; then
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
        elif ! mv -f "$new" "$archive" || ! echo "$sum  $name" >"$archive.sha256" \
             || ! cp "$manifest" "$dst_dir/LEFT_ON_NODE.sha256" || ! sync -f "$dst_dir"; then
          verdict="NÃO CONFERIDA (a troca para $archive ou o registro do SHA-256 não foi confirmado)"
        else
          verdict="completa ($name: $count arquivos, $(( (size + 1048575) / 1048576 )) MiB, SHA-256 $sum$left_note)"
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
    sed -n '2,19p' "$0"
    exit 2
    ;;
esac
