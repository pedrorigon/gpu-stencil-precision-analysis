# Identidade das estratégias de precisão

A chave científica é `(application, strategy_id)`. O [catálogo canônico](../applications/integration/strategy-catalog.json) agrupa os registros por aplicação e descreve armazenamento, cálculo, acumulação, coeficientes, arredondamento, formulação, escala e emulação. Os manifestos oferecem apenas entradas ativas no domínio do desenho.

| Aplicação | `strategy_id` | Implementação |
|---|---|---|
| Ambas | `fp16-state` | `fp16s`, com cálculo e acumulação FP32 |
| HotSpot3D | `fp16-increment-sr` | `fp16dsr` |
| Fletcher | `bf16-difference` | `bf16`, a implementação padrão fixada pelo estudo |
| Fletcher | `fp16-tensor` | `tc16` e revisões explicitamente selecionáveis |
| Ambas | `fp64-int8-emulated` | Alternativas de MMA, resíduos CRT ou DP4A conforme a aplicação |

`implementation_id` seleciona o binário ou sua opção de execução. `kernel_version` registra a versão do kernel. FMA, arquitetura mínima, unidade e precisão efetiva pertencem à implementação. No HotSpot3D, `steps_per_tile` identifica a fusão temporal. Uma ablação entre versões precisa fixar o identificador de cada implementação no desenho. Declare `implementation_id` em `factors` e inclua a coluna no CSV. O executor verifica se a implementação pertence à estratégia da linha. Para o desenho vigente, o padrão congelado no catálogo basta. As versões retidas são caminhos de cálculo cujo comportamento pode ser estudado com um contraste explícito.

O ReproHPC verifica os níveis e grava a origem e SHA-256 dos catálogos. A preparação associa cada linha a `strategy_label`, `strategy_id`, `implementation_id` e `kernel_version`. O CSV de resultados também registra `precision`, o argumento do executável. A análise usa o rótulo do catálogo e distingue múltiplas implementações de uma estratégia quando aparecem juntas.
