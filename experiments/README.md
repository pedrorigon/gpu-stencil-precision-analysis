# Experimentos científicos

- [1. Piloto de dimensionamento R5](precision-replication-pilot/README.md) estima o número de alocações e blocos. O desenho prevê 108 ensaios num único nó escolhido antes da execução.
- [2. Desempenho e fidelidade](precision-tradeoff/README.md) é o estudo confirmatório. O desenho de 270 ensaios por alvo é preliminar até a decisão de dimensionamento.

Os diagnósticos exploratórios iniciais cobrem [E1a, fidelidade dos campos](../lab-notebook/precision-e1a-fields/index.qmd), [E2a, refinamento temporal](../lab-notebook/precision-e2-temporal/index.qmd), [E2b, refinamento horizontal](../lab-notebook/precision-e2-horizontal/index.qmd), [E4a, perda de incrementos](../lab-notebook/precision-e4a-increments/index.qmd) e [E6a, tráfego em L2 e DRAM](../lab-notebook/precision-e6a-profile/index.qmd). Os respectivos pré-registros definem quando cada evidência pode orientar o contraste seguinte.

Cada diretório declara aplicação, nível de estratégia, desenho, controles, métricas e análises em `experiment.json`. O pré-registro vive em [lab-notebook/](../lab-notebook/index.qmd). `_config/` contém alvos e perfis de armazenamento, imagem e intérprete específicos do projeto. O ReproHPC fornece os perfis de infraestrutura e os controles genéricos dos clusters.

`_tools/archive_raw.py` verifica a elegibilidade de um pacote científico antes de aplicar a política de custódia. Protocolo, dados brutos, derivados e interpretação têm origens e papéis identificáveis. [Integração](../docs/reprohpc-integration.md) · [Custódia](../docs/campanhas.md)
