#!/usr/bin/env bash
# Verifica que as cópias de terceiros em third_party/<dir> continuam idênticas ao commit fixado
# (manifesto SHA-256) e, com --fetch-missing, baixa os arquivos ausentes (dados grandes não
# versionados) do commit exato, validando o SHA-256 antes de aceitá-los.
# Saída != 0 se algum arquivo divergir do manifesto ou se um download falhar.
# Uso: third_party/verify_sources.sh [--fetch-missing]
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fetch=0
[[ "${1:-}" == "--fetch-missing" ]] && fetch=1

status=0
while IFS=$'\t' read -r name url commit license dir; do
  [[ -z "$name" || "$name" == \#* ]] && continue
  man="$here/manifests/$name.sha256"
  root="$here/$dir"
  ok=0 bad=0 missing=0 fetched=0
  echo "== $name @ $commit ($license)"
  while read -r sum path; do
    file="$root/$path"
    if [[ ! -f "$file" ]]; then
      if (( fetch )); then
        raw="${url/github.com/raw.githubusercontent.com}/$commit/$path"
        mkdir -p "$(dirname "$file")"
        if curl -fsSL --retry 3 -o "$file.part" "$raw" &&
           [[ "$(sha256sum "$file.part" | cut -d' ' -f1)" == "$sum" ]]; then
          mv "$file.part" "$file"; fetched=$((fetched + 1)); continue
        fi
        rm -f "$file.part"; echo "   FALHA ao obter/verificar $path" >&2; status=1
      fi
      missing=$((missing + 1)); echo "   ausente: $path"
      continue
    fi
    if [[ "$(sha256sum "$file" | cut -d' ' -f1)" == "$sum" ]]; then
      ok=$((ok + 1))
    else
      bad=$((bad + 1)); status=1; echo "   DIVERGE do commit fixado: $path" >&2
    fi
  done <"$man"
  echo "   íntegros: $ok  baixados: $fetched  ausentes: $missing  divergentes: $bad"
done <"$here/sources.lock"
exit $status
