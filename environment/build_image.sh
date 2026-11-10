#!/usr/bin/env bash
# Gera a imagem OCI do flake (.#container) para a arquitetura desta máquina e grava em ~/gpu-stencil-images/ o arquivo
# comprimido e o SHA-256 (DEC-018, DEC-033): gpu-stencil-env-<tag>.tar.gz em x86_64 (o nome de sempre) e
# gpu-stencil-env-<tag>-<arquitetura>.tar.gz nas demais (a grace é aarch64). A imagem só depende de flake.nix e flake.lock:
# a mesma revisão do nixpkgs dá as mesmas versões de ferramentas nas duas arquiteturas.
#   - Com Nix na máquina: nix build .#container.
#   - Sem Nix (nós do PCAD): o Nix roda dentro do Podman, na imagem oficial nixos/nix, só com flake.nix e flake.lock do
#     commit atual. Exige internet no nó (item "internet" de experiments/runner/preflight.py) e uns 20 GB livres no
#     armazenamento do Podman (/scratch/<usuário>/.containers/storage no PCAD).
# Num nó do PCAD, dentro do job (por acesso direto; nada roda no frontend), da raiz do repositório:
#   environment/build_image.sh [--out DIR] [--nix-image IMAGEM] [--force]
# Ainda não executado em aarch64 (09/11/2026): a primeira execução num nó grace é a validação (environment/README.md §4.6).
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Imagem construtora fixada (DEC-041, achado P2): nixos/nix 2.35.4 (22/10/2026), pelo digest da lista de manifestos
# (amd64 e arm64), e não a "latest", que muda. O digest e a versão do Nix usados vão para <arquivo>.builder.
out="$HOME/gpu-stencil-images" force=0
nix_image="docker.io/nixos/nix@sha256:f159a58f390677f41e8e900a74b6e2f9c7f27b364122ae6acf7a652ce6c551c0"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out) out="$2"; shift 2 ;;
    --nix-image) nix_image="$2"; shift 2 ;;
    --force) force=1; shift ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done
die() { echo "ERRO: $*" >&2; exit 1; }
log() { echo "[$(date '+%F %T')] $*"; }

arch="$(uname -m)"
rev="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["nodes"]["nixpkgs"]["locked"]["rev"][:7])' \
       "$repo/flake.lock")" || die "revisão do nixpkgs ilegível em flake.lock"
name="gpu-stencil-env-nixpkgs-$rev"
[[ "$arch" == x86_64 ]] || name="$name-$arch"
name="$name.tar.gz"
mkdir -p "$out"
[[ ! -e "$out/$name" || $force == 1 ]] || die "$out/$name já existe (--force para refazer)"
# Escrito ao lado do destino e renomeado no fim: nada pela metade fica com o nome final.
partial="$out/$name.partial"
trap 'rm -f "$partial"' EXIT

if command -v nix >/dev/null 2>&1; then
  log "Nix local: nix build .#container ($arch)"
  script="$(nix --extra-experimental-features 'nix-command flakes' build "$repo#container" --no-link --print-out-paths)"
  "$script" | gzip >"$partial"
else
  command -v podman >/dev/null 2>&1 || die "nem nix nem podman nesta máquina"
  log "Nix no Podman ($nix_image) com flake.nix e flake.lock de $(git -C "$repo" rev-parse --short HEAD) ($arch)"
  git -C "$repo" archive --format=tar HEAD flake.nix flake.lock \
    | podman run --rm -i "$nix_image" sh -c '
        set -eu
        mkdir -p /src && tar -x -C /src
        script="$(nix --extra-experimental-features "nix-command flakes" --option sandbox false \
                  --option build-users-group "" build --no-link --print-out-paths "path:/src#container")"
        "$script" | gzip' >"$partial" \
    || die "build no Podman falhou (internet no nó? espaço no armazenamento do Podman?)"
  builder="nix_image=$nix_image
nix_version=$(podman run --rm "$nix_image" nix --version 2>/dev/null)"
fi
[[ -s "$partial" ]] || die "imagem vazia"
mv "$partial" "$out/$name"
(cd "$out" && sha256sum "$name" >"$name.sha256")
printf '%s\nflake_lock_sha256=%s\ncommit=%s\n' "${builder:-nix_local=$(nix --version 2>/dev/null)}" \
  "$(sha256sum "$repo/flake.lock" | cut -d' ' -f1)" "$(git -C "$repo" rev-parse HEAD)" >"$out/$name.builder"
log "imagem em $out/$name ($(du -h "$out/$name" | cut -f1)); SHA-256 em $name.sha256"
log "factorial.sbatch e pcad_session.sh a carregam sozinhos (gzip -dc ... | podman load) e conferem a arquitetura"
