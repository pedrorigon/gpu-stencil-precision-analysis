# Geradores da apresentação da Etapa 2

Os scripts registram a preparação da apresentação baseada no pré-relatório de 09/11/2026. As figuras e afirmações
referem-se às campanhas históricas da RTX 4090 no tupi5. Os resultados posteriores de precisão v2 na RTX 3070 estão
em `results/precision-v2-20261109` e não substituem silenciosamente os dados dessa apresentação.

O gerador vigente é `etapa2_apresentacao.py`: produz 15 slides principais e quatro comparações animadas intercaladas
nos resultados. `etapa2_google_slides.py` fornece as primitivas nativas de formas, texto, tabelas e referências a
imagens. A saída é uma especificação JSON local; a aplicação das requisições e a publicação das imagens dependem
de um cliente autenticado do Google Slides. Rodar os geradores não altera a apresentação remota.

Entradas necessárias, preservadas no ambiente de análise:

- `results/etapa2/numbers.tex` e `results/etapa2/tables/`, produzidos pelo caderno `etapa2_analise.ipynb`.
- `data/tupi5/`, com o conjunto consolidado das campanhas.
- `report/etapa2/pre_relatorio.pdf`, os dois painéis selecionados do plano xz exportados em
  `results/tmp/etapa2-google-slides/prerelatorio/` e as figuras extraídas usadas pela apresentação.
- `results/etapa2_slides/gifs/` e o manifesto de vídeo em
  `results/propagation_tupi5_20261108T194246Z/videos_manifest.json`.

Da raiz do repositório, no ambiente Nix de análise (inclui patchwork, ggrepel e as fontes):

```sh
nix develop --command Rscript analysis/etapa2_slides_figures.R
nix develop --command Rscript analysis/etapa2_apresentacao_visuais.R
python3 analysis/etapa2_apresentacao.py results/tmp/etapa2-google-slides/build
```

O Python dos geradores de imagens requer numpy e Pillow. Para refazer as comparações a partir dos checkpoints:

```sh
python3 analysis/render_comparison_gifs.py \
  data/raw/propagation_tupi5_20261108T194246Z results/etapa2_slides/gifs
python3 tests/analysis/test_comparison_gifs.py
```

As escalas são globais e comuns às estratégias: pressão em asinh e diferença absoluta em log. Os testes conferem
decodificação de formatos nativos, subnormais, não finitos, quadros, paleta, duração e rejeição de amostragens
incompatíveis. A contagem de slides e a ordem são registradas no `manifest.json` do build.

`etapa2_slides_build.py` é a especificação anterior, mantida como registro da primeira composição. Ela gera o
conteúdo dos slides 2–19 para complementar a capa do template; o fluxo vigente e a ordem intercalada estão em
`etapa2_apresentacao.py`. Os dados consolidados e painéis extraídos são pré-requisitos locais: os scripts não
substituem entradas ausentes por valores inventados.
