# GPU Stencil Precision Analysis

Trabalho final de Análise de Desempenho (INF01146, PPGC/UFRGS). O estudo mede, em GPUs NVIDIA, o compromisso entre
desempenho, recursos e fidelidade numérica de 65 estratégias de precisão em duas aplicações stencil 3D: o Fletcher
(propagação de ondas) e o HotSpot3D (difusão térmica).

- Relatório: [`report-etapa3/relatorio.pdf`](report-etapa3/relatorio.pdf), com a declaração do uso de IA na seção 7
- Slides: [`report-etapa3/slides/slides.pdf`](report-etapa3/slides/slides.pdf), com a fala em
  [`roteiro.md`](report-etapa3/slides/roteiro.md)

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `report-etapa3/` | relatório (LaTeX, template ACM 2.14), slides e o código R que gera figuras, tabelas e números |
| `applications/` | solvers CUDA, cargas, build e adaptador do ReproHPC |
| `reprohpc/` | submódulo ReproHPC: orquestração, controles e verificação das execuções |
| `experiments/` | definição, desenho e perfis de implantação de cada experimento |
| `experiments-raw-output/` | dados brutos das execuções (Git LFS) |
| `experiments-results/` | edições das análises |
| `analysis/` | consolidação e análise fatorial em R |
| `lab-notebook/` | pré-registros e notebooks Quarto dos experimentos |
| `validations/` | validações: protocolos, resultados e brutos (Git LFS) |
| `tests/` | testes de corretude, regressão, runner e análise |
| `flake.nix` | ambientes de software fixados |

Os experimentos são `precision-strategies-e3` (tempo), `precision-tradeoff` (energia), `precision-boundaries` (bits) e
`precision-placement` (arredondamento), cada um com um diretório em `experiments/`, `lab-notebook/` e
`experiments-results/`. O tempo na GH200 está em `validations/etapa3-gh200/`, e a evolução do erro, em
`validations/precision-e1a-fields/`.

## Requisitos

- Nix 2.27 ou superior, com flakes
- Git LFS
- GPU NVIDIA em Linux, apenas para compilar e executar os solvers

## Instalação

```bash
git clone --recurse-submodules https://github.com/pedrorigon/gpu-stencil-precision-analysis.git
cd gpu-stencil-precision-analysis
```

Os pacotes de brutos (`*.tar.zst`) ficam fora do checkout padrão do Git LFS. Para restaurar e conferir um pacote:

```bash
ARCHIVE=validations/raw-output/etapa3-dev/gh200/run-2085441.tar.zst
git lfs pull -I "$ARCHIVE" -X ""
(cd "$(dirname "$ARCHIVE")" && sha256sum -c "$(basename "$ARCHIVE").sha256")
tar --zstd -xf "$ARCHIVE" -C "$(dirname "$ARCHIVE")"
```

## Ambientes

| Comando | Uso |
|---|---|
| `nix develop .#report` | relatório e slides |
| `nix develop .#controller` | ReproHPC, análises em R e testes sem GPU |
| `nix develop .#node` | build CUDA e execução nos nós de GPU |

## Relatório e slides

```bash
nix develop .#report --command make -C report-etapa3        # análise, relatório e slides
nix develop .#report --command make -C report-etapa3 pdf    # só o relatório
```

O `make` confere cada entrada contra o seu manifesto, refaz `dados/`, `figuras/` e `tabelas/` e compila o relatório e os
slides. Uma guarda interrompe o build quando uma frase do texto deixa de valer para os dados. A análise lê as edições de
`experiments-results/`, os resultados de `validations/results/` e os pacotes de `validations/raw-output/etapa3-dev/`
(fidelidade e GH200), restaurados como acima. As amostras de campo da triagem (`validations/raw-output/etapa3-dev/tupi1/`)
e da evolução do erro (`validations/raw-output/precision-e1a-fields/`, 4,1 GB) não estão no repositório, por tamanho. Sem
elas, `make pdf` e `latexmk -xelatex slides.tex`, em `report-etapa3/slides/`, compilam com as figuras versionadas.

## Build e testes

```bash
nix develop .#node
build_dir=$(applications/build.sh)
ctest --test-dir "$build_dir" --output-on-failure    # requer GPU NVIDIA
```

```bash
nix develop .#controller --command python3 -m pytest tests/runner tests/analysis    # sem GPU
nix build .#checks.x86_64-linux.study    # os mesmos testes e a reprodução dos desenhos gerados
```

## Executar e analisar um experimento

No shell `controller`, com um perfil de implantação de `experiments/_config/`:

```bash
EXP=experiments/precision-strategies-e3 PROFILE=experiments/_config/pcad.json
reprohpc experiment design "$EXP"                       # confere o desenho gerado
reprohpc experiment validate "$EXP" --deployment "$PROFILE"
reprohpc experiment plan "$EXP" --target tupi --deployment "$PROFILE"
reprohpc experiment run "$EXP" --target tupi --deployment "$PROFILE" --mode batch
reprohpc experiment fetch "$EXP" --target tupi --execution "$ID" --deployment "$PROFILE"
python3 analysis/finalize.py "$EXP" --run "$RUN"        # edição da análise e notebook
python3 experiments/_tools/archive_raw.py "$RUN"        # pacote dos brutos; --publish --usage RECIBO envia ao Git LFS
```

`RUN` é o diretório local da execução, em `experiments-raw-output/<experimento>/<nó>/`. A imagem de contêiner para nós
sem Nix é gerada por:

```bash
reprohpc image build --flake . --attribute container --reference gpu-stencil-env:nixpkgs-6f06d20 \
  --output "$PWD/.reprohpc/images/stencil-runtime.tar.gz"
```

As sessões do experimento de tempo em alocações Slurm já existentes usam `experiments/_tools/existing-allocation-session.sh`.

## Histórico

Os documentos de planejamento citados nos pré-registros e no código (plano de análise, projeto experimental e registro de
decisões) estão no commit `0a1a7bd`, o último com o diretório `docs/`:

```bash
git show 0a1a7bd:docs/09-plano-de-analise.md
```
