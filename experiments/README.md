# Experimentos científicos

**[DEC-080]** Este diretório contém apenas experimentos científicos: perguntas registradas do Paper 1, com implementações validadas, baselines competitivos, ambiente qualificado e desenho definido antes da coleta. Um experimento só começa quando atende aos critérios G1–G7 de prontidão do [plano](../docs/11-plano-execucao-pesquisa.md). Desenvolvimento e validações ficam em [validations/](../validations/index.qmd), inclusive quando medem tempo, tráfego ou erro em GPU.

- [X6. Desempenho e fidelidade](precision-tradeoff/README.md) é o estudo confirmatório integrado de 18 células, dimensionado pelo piloto de variância V13 (DEC-089). Registrado em 05/12/2026, depois da verificação dos critérios G1–G7.
- [X6 sob trava fixa](precision-tradeoff-fixed-lock/README.md) é a análise secundária pré-registrada do X6 (DEC-081, DEC-091).
- [X1. Fronteiras de adequação](precision-boundaries/README.md) testa a H4 e a H3 com os formatos lógicos (E, M), na grade em volta das transições da triagem V20 (DEC-093 e DEC-094). Registrado em 06/12/2026, depois da verificação dos critérios G1–G7.
- [X2. Viés, estagnação e colocação](precision-placement/README.md) testa a H1, reformulada para o viés do RN, e a H2 (razão √2 do RMS sob SR) nas posições de incremento e escrita, com o C1, pela triagem V21 (DEC-095 e DEC-097). Registrado em 07/12/2026, depois da verificação dos critérios G1–G7.
- X3–X5, X7 e X8 estão definidos no [plano](../docs/11-plano-execucao-pesquisa.md) e entram aqui quando seus pré-requisitos forem atendidos.

Cada diretório declara aplicação, nível de estratégia, desenho, controles, métricas e análises em `experiment.json`. O pré-registro vive em [lab-notebook/](../lab-notebook/index.qmd). `_config/` contém alvos e perfis de armazenamento, imagem e intérprete específicos do projeto. O ReproHPC fornece os perfis de infraestrutura e os controles genéricos dos clusters.

`_tools/archive_raw.py` verifica a elegibilidade de um pacote científico, ou de validação pela DEC-104, antes de aplicar a política de custódia. Protocolo, dados brutos, derivados e interpretação têm origens e papéis identificáveis. [Integração](../docs/reprohpc-integration.md) · [Custódia](../docs/campanhas.md)
