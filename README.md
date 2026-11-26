# GPU Stencil Precision Analysis

Trabalho Final de Análise de Desempenho (INF01146), PPGC/UFRGS. O estudo mede o compromisso entre desempenho, recursos e fidelidade numérica de estratégias de precisão em Fletcher, para propagação acústica, e HotSpot3D, para difusão térmica, em GPUs NVIDIA.

A série científica começa na arquitetura integrada ao ReproHPC. O primeiro passo de campo é a validação técnica. Depois vêm o piloto exploratório de dimensionamento e o estudo confirmatório, cujo desenho final depende do piloto. [Decisões e pendências](docs/06-decisoes-e-pendencias.md) · [Diário científico](lab-notebook/index.qmd)

| Caminho | Responsabilidade |
|---|---|
| [applications/](applications/README.md) | Solvers CUDA, código numérico comum, baselines originais, cargas, build e adaptação ao ReproHPC |
| [reprohpc/](reprohpc/README.md) | Submódulo fixado. Planejamento, orquestração, controles, retomada, publicação e verificação |
| [experiments/](experiments/README.md) | Definições científicas, desenhos, perfis de implantação do estudo e arquivamento |
| [experiments-raw-output/](experiments-raw-output/README.md) | Brutos por experimento, nó e execução. Pacotes científicos encerrados em Git LFS |
| [experiments-results/](experiments-results/README.md) | Análises por execução e sínteses de execuções verificadas |
| [analysis/](analysis/) | Consolidação, análise fatorial em R e diagnósticos numéricos |
| [lab-notebook/](lab-notebook/README.md) | Sequência científica, pré-registros, análises renderizadas e revisão humana |
| [validations/](validations/README.md) | Validação de campo, publicação, Grid’5000 e protocolo de overhead |
| [tests/](tests/) | Corretude numérica, regressões, integração e análise com dados sintéticos |
| [docs/](docs/) | Fontes da disciplina, metodologia, critérios e operação do projeto |

Inicialize os submódulos com `git submodule update --init --recursive --checkout`. Use `nix develop .#controller` com Nix 2.27 ou superior para conferir o desenho e analisar dados. O shell `.#node` e a imagem OCI fornecem o build CUDA em Linux. [Fluxo ReproHPC](docs/reprohpc-integration.md) · [Build CUDA](docs/cuda-build.md) · [Custódia](docs/campanhas.md)

[Requisitos oficiais](docs/references/oficiais/descricao-trabalho.pdf) · [Etapa 1 vigente](docs/references/oficiais/etapa-1-atualizada.pdf) · [Plano de análise](docs/09-plano-de-analise.md)
