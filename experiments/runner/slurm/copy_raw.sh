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
#   copy_raw.sh can-copy JOB MÍNIMO_S [ORIGEM [part]]
#       código 1, com o motivo, se faltar menos que MÍNIMO_S para o fim do job ou, com ORIGEM, menos que o tempo estimado da
#       cópia dela (o tamanho do que vai, a STENCIL_COPY_RATE_MIB_S = 8 MiB/s, com folga): uma cópia de dezenas de GiB
#       começada a 15 min do fim seria interrompida pelo Slurm com E/S em andamento. "part": só o que a parte levaria.
#   copy_raw.sh estimate ORIGEM [part]                segundos estimados da cópia (o mesmo cálculo)
#   copy_raw.sh final ORIGEM ARQUIVO.tar MARCA RÓTULO [DIR...]
#       cópia final: tar no disco local, ao lado de ORIGEM; cópia para ARQUIVO.tar.new; sync no destino e em cada DIR;
#       conferência pelo SHA-256; ARQUIVO.tar.new vira ARQUIVO.tar, com ARQUIVO.tar.sha256; o resultado em MARCA, também
#       gravado com sync. Código 0 se a cópia está completa; 1 se incompleta ou não conferida.
#   copy_raw.sh part ORIGEM PASTA MARCA RÓTULO [DIR...]
#       cópia incremental da coleta fragmentada (DEC-040): só os arquivos criados ou alterados desde a última parte
#       conferida vão para PASTA/part-NNNN.tar (com .sha256), pelo mesmo caminho da cópia final (tar local, sync, SHA-256
#       relido). O carimbo da última parte fica no disco do nó, ao lado de ORIGEM (.copy_state), e só avança quando a parte
#       confere: uma parte que falha ou não cabe no tempo do job vai inteira na seguinte. As partes, aplicadas em ordem
#       (shards.py consolidate), reconstroem o que a cópia final levaria. LEFT_ON_NODE.sha256 é cumulativo.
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

state_dir() { echo "$(dirname "$(cd "$1" && pwd)")/.copy_state"; }  # no disco do nó, fora da própria ORIGEM
# Como members/left_on_node, mas só o que foi criado ou alterado desde o carimbo da última parte conferida (se houver):
# -cnewer pega também o que foi criado com data de modificação antiga (cópias que preservam a data).
since() {
  local stamp; stamp="$(state_dir "$1")/last"
  if [[ -e "$stamp" ]]; then (cd "$1" && find . "${@:2}" \( -newer "$stamp" -o -cnewer "$stamp" \) -print0 | LC_ALL=C sort -z)
  else (cd "$1" && find . "${@:2}" -print0 | LC_ALL=C sort -z); fi
}
part_members() {
  since "$1" \( -type f -o -type l \) \( -path '*/fields/*' -o ! \( -name '*.bin' -o -name '*.mp4' \) \) \
    ! \( -type f -path '*/fields/*' -size +"${max_field}c" \)
}
part_left_on_node() { since "$1" -type f -path '*/fields/*' -size +"${max_field}c"; }
estimate() {  # segundos estimados para copiar ORIGEM (inteira, ou só a próxima parte) até o /home
  local bytes rate=$(( ${STENCIL_COPY_RATE_MIB_S:-8} * 1048576 ))
  if [[ "${2:-}" == part ]]; then bytes="$(part_members "$1" | (cd "$1" && xargs -0 -r stat -c %s) | awk '{s += $1} END {print s + 0}')"
  else bytes="$(members "$1" | (cd "$1" && xargs -0 -r stat -c %s) | awk '{s += $1} END {print s + 0}')"; fi
  echo $(( bytes / rate * 5 / 4 + 120 ))  # folga de 25% e dois minutos para o tar, o sync e a conferência
}

case "${1:-}" in
  can-copy)
    [[ $# -ge 3 && $# -le 5 ]] || { echo "uso: copy_raw.sh can-copy JOB MÍNIMO_S [ORIGEM [part]]" >&2; exit 2; }
    need="$3"
    if [[ -n "${4:-}" && -d "$4" ]]; then
      needed="$(estimate "$4" "${5:-}")"
      (( needed > need )) && need="$needed"
    fi
    # Fim do job desconhecido (sem limite, squeue indisponível): a cópia pode começar.
    if left="$(bash "$here/job_time_left.sh" "$2")" && (( left < need )); then
      if (( need > $3 )); then echo "faltam só $left s para o fim do job, e a cópia leva cerca de $need s"
      else echo "faltam só $left s para o fim do job"; fi
      exit 1
    fi
    ;;
  estimate)
    [[ $# -ge 2 && -d "$2" ]] || { echo "uso: copy_raw.sh estimate ORIGEM [part]" >&2; exit 2; }
    estimate "$2" "${3:-}"
    ;;
  part)
    [[ $# -ge 5 ]] || { echo "uso: copy_raw.sh part ORIGEM PASTA MARCA RÓTULO [DIR...]" >&2; exit 2; }
    src="$2" dst_dir="$3" mark="$4" label="$5"
    shift 5
    [[ -d "$src" ]] || { echo "origem inexistente: $src" >&2; exit 1; }
    state="$(state_dir "$src")"
    mkdir -p "$dst_dir" "$state" || exit 1
    last_part="$(ls -1 "$dst_dir" 2>/dev/null | sed -n 's/^part-\([0-9]\{4\}\)\.tar$/\1/p' | sort | tail -n 1)"
    name="$(printf 'part-%04d.tar' $(( 10#${last_part:-0} + 1 )))"
    staged="$state/$name.local" new="$dst_dir/$name.new"
    rm -f "$staged" "$dst_dir"/part-*.tar.new
    verdict=""
    manifest="$src/LEFT_ON_NODE.sha256"  # cumulativo: os estados que ficam no nó, de todas as partes
    if ! part_left_on_node "$src" | (cd "$src" && xargs -0 -r sha256sum) >"$manifest.new" \
       || ! { cat "$manifest" 2>/dev/null; cat "$manifest.new"; } | awk '{seen[$2] = $0} END {for (k in seen) print seen[k]}' \
            | LC_ALL=C sort -k2 >"$manifest.tmp"; then
      verdict="INCOMPLETA (a lista dos estados que ficam no nó não foi gravada)"
    elif cmp -s "$manifest.tmp" "$manifest"; then
      rm -f "$manifest.tmp"  # igual à anterior: não é regravada, para não virar uma parte só com ela
    elif ! mv -f "$manifest.tmp" "$manifest"; then
      verdict="INCOMPLETA (a lista dos estados que ficam no nó não foi gravada)"
    fi
    rm -f "$manifest.new"
    # O que mudar a partir daqui fica para a parte seguinte (o que mudar durante esta cópia vai nas duas).
    touch "$state/next" || exit 1
    count="$(part_members "$src" | tr -cd '\0' | wc -c)"
    if [[ -n "$verdict" ]]; then
      :
    elif (( count == 0 )); then
      verdict="completa (nada novo desde a parte $last_part)"
    elif ! part_members "$src" | tar -C "$src" --null --no-recursion -T - -cf "$staged"; then
      verdict="INCOMPLETA (o tar da parte no disco local falhou)"
    elif [[ "$(tar -tf "$staged" | wc -l)" != "$count" ]]; then
      verdict="INCOMPLETA (o tar local não tem os $count arquivos da parte)"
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
        elif ! mv -f "$new" "$dst_dir/$name" || ! echo "$sum  $name" >"$dst_dir/$name.sha256" \
             || ! cp "$manifest" "$dst_dir/LEFT_ON_NODE.sha256" || ! sync -f "$dst_dir"; then
          verdict="NÃO CONFERIDA (a troca para $dst_dir/$name ou o registro do SHA-256 não foi confirmado)"
        else
          verdict="completa ($name: $count arquivos, $(( (size + 1048575) / 1048576 )) MiB, SHA-256 $sum)"
        fi
      fi
    fi
    rm -f "$staged"
    if [[ "$verdict" == completa* ]]; then mv -f "$state/next" "$state/last"  # só uma parte conferida avança o carimbo
    else rm -f "$new" "$state/next"; fi
    echo "$(date -u +%FT%TZ) $label: parte $verdict" >"$mark" || exit 1
    if ! sync -f "$mark"; then
      echo "parte NÃO CONFERIDA: a gravação da marca $mark não foi confirmada" >&2
      exit 1
    fi
    echo "parte $verdict"
    [[ "$verdict" == completa* ]]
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
    sed -n '2,30p' "$0"
    exit 2
    ;;
esac
