# 09 — Plano de análise do fatorial v2 (fixado antes da coleta)

**Status:** [PROPOSTA aprovada com a DEC-041, 10/11/2026]. Este plano é fixado **antes** da primeira consolidação de
dados de desempenho do desenho v2 e só muda por decisão registrada no `docs/06`, com o motivo e a data. A versão de
máquina é `analysis/factorial/plan.json`; a análise grava o hash dos dois arquivos em cada saída.

**Escopo:** campanhas do esquema `unified_stencil_experiment/2` (desenho v2), por nó. As campanhas anteriores
(`data/raw/`, `results/` da Etapa 2) não entram nos modelos deste plano.

## 1. Perguntas, hipóteses e contrastes

Perguntas derivadas dos objetivos da Etapa 1 (slide 4). Cada hipótese tem um contraste e uma figura.

| Pergunta | Hipótese ou estimativa | Contraste | Figura |
|---|---|---|---|
| Q1. Quanto cada estratégia custa em relação ao FP64 e ao FP32? (objetivos 1 e 2) | Estimativa: razão de médias geométricas do tempo de kernels por simulação, `R = T(s)/T(ref)`, por carga e nó, com IC de 95%. “Mais rápida” só quando o IC inteiro fica abaixo de `1 − SESOI`. | `s` contra `fp64` e contra `fp32`, mesma carga e nó | F1 |
| Q2. Quanto cada estratégia degrada o resultado? (objetivo 3) | H2a: o erro cresce com o número de passos (inclinação positiva de `log E(t_k)` em `log k`). H2b: a aprovação segue o critério da aplicação. | Curvas E(t_k) por estratégia; aprovação por estratégia e carga | F4, T2 |
| Q3. O efeito depende da carga e do nó? (objetivo 4) | H3: o ganho relativo do armazenamento compacto cresce quando a carga sai da L2 (regime de memória). H4: a ordenação das estratégias por custo é a mesma nos dois nós. | H3: interação estratégia × carga, razão nas cargas grandes contra as pequenas. H4: τ de Kendall entre nós. | F5, F6 |
| Q4. Qual o compromisso custo × fidelidade? (objetivo 5) | Estimativa: fronteira de Pareto por carga e nó. | Dominância (custo e erro) | F3 |
| Q5. O que falha e por quê? (H5 do `docs/02`) | Relato completo: falhas finais, censuradas, memória insuficiente, domínio não suportado, valores não finitos. | — | T3 |
| Q6. Qual o efeito de cada dimensão da estratégia? | Estimativa por contrastes em pares que diferem numa só dimensão (arredondamento, armazenamento, cálculo, acumulação, escala, forma de atualização, unidade). | Pares gerados do `strategies.json` | F7 |

A ordem de classificação entre nós (H4) é lida com o ponto de operação de cada nó ao lado: a trava de clock registrada
na sessão (`gpu_lock_mhz`, DEC-072). Na DEC-041 eram tupi5 a 2535 MHz e grace1 a 1275 MHz; a coorte da DEC-047 rodou na
tupi6 e na grace2 (emenda aprovada, DEC-073).

## 2. Métricas

- **Primária de tempo:** tempo de kernels por simulação, `kernel_time_per_sim_s` = mediana dos tempos por repetição
  interna da região medida (DEC-041). Vazão derivada: `cell_updates / kernel_time_per_sim_s`.
- **Secundárias:** `time_total_s` (definição de cada aplicação, apresentada separada por aplicação); energia por
  simulação `energy_region_mj / repetitions` (só acima da duração mínima validada, seção 6); potência média; memória de pico.
- **Fidelidade:** `relative_l2_error`, `max_abs_error`, `max_abs_error_rel_running_plane_max` (Fletcher, malha
  inteira, só registro), `max_abs_error_rel_running_plane_max_interior` (Fletcher, domínio físico), ULP; aprovação:
  HotSpot3D `max_abs_error ≤ 0,001 K`; Fletcher `max_abs_error_rel_running_plane_max_interior ≤ 0,1` nos campos p e
  q (DEC-046: o critério de `compare_fp.py` sem o halo e a camada absorvente, onde a referência tem valores ínfimos).
- **Evolução do erro:** métricas nas amostras do campo a cada 1/10 dos passos (`evolution_all.csv`).

A DEC-050 define um protocolo de adequação para o artigo de caracterização. Sua reanálise tem saídas próprias
e registra os resultados da DEC-046 conforme gravados na campanha. Ver a seção de adequação em `docs/05`.

## 3. Regra de validade (única, gravada pelo executor)

Uma execução entra na análise de desempenho só com `valid = true`. A coluna `invalid_reasons` traz os motivos:
`status`, `contaminated`, `concurrency_unknown`, `no_samples`, `sm_clock`, `mem_clock`, `power_limit`, `region_short`.
`mem_clock` exige uma variação do clock de memória maior que 0,5% do maior valor lido na região (DEC-046: 9.000 e
9.001 MHz são a leitura do NVML, não uma troca de estado).
`valid` vazio quer dizer “desconhecido” (por exemplo, sem amostra NVML) e conta como inválido. A análise não
recalcula a regra; confere apenas que nenhuma linha com `valid = true` viola as invariantes da seção 8.

## 4. Tentativas, falhas e censura

- **Padrão:** a primeira tentativa válida de cada linha do desenho. **Sensibilidade:** todas as tentativas válidas.
- `failed_final` e `censored` (tempo-limite) entram como resultado: tabela própria, com o tempo informado como “> limite”.
- `resource_unavailable` e `domain_unsupported` são resultados da combinação, não falhas.

## 5. Modelo e inferência

- Por nó e aplicação: `log(T) ~ estratégia × carga + (1 | bloco) + (1 | bloco:sessão)` (efeitos multiplicativos,
  Jain 1991; modelos mistos, Bates et al. 2015). Razões e IC a partir do modelo; resíduos inspecionados (quantis,
  resíduo × ordem, resíduo × temperatura inicial).
- **Robustez:** razão de médias geométricas com IC por bootstrap de blocos (10.000 reamostras, semente 20261111).
- **Menor efeito de interesse (SESOI):** 5% em tempo e em energia. Afirmar equivalência só com o IC de 90% inteiro
  dentro de ±5% (dois testes unilaterais, Lakens 2017).
- **Multiplicidade:** contrastes da seção 1 são confirmatórios; os demais são exploratórios, com controle da taxa de
  falsas descobertas (Benjamini–Hochberg, q = 0,05). Intervalos sobrepostos não são usados como teste.
- **Componentes de variância:** bloco, sessão e resíduo, com IC, para a regra de réplicas (seção 7).
- **Blocos atômicos (emenda aprovada, DEC-073):** quando cada bloco cabe numa sessão e uma sessão contém vários
  blocos, o modelo ganha a interação sessão × célula, os contrastes usam os gl dessa interação e o bootstrap reamostra
  sessões. Especificação e evidência na [emenda](09-emenda-blocos-atomicos.md).

## 6. Energia

Energia só é resultado depois do experimento de validação na tupi1 (DEC-041, M1), que fixa a duração mínima
`energy_min_region_s`. Até lá, os números de energia são descritivos. A temperatura inicial entra como covariável.

## 7. Réplicas

O desenho tem 15 blocos. Depois dos blocos 1 a 3 (em ao menos três sessões), estimar as componentes de variância e a
meia-largura esperada do IC de 95% dos contrastes da seção 1. Se a meta de **0,5%** já for atingida com k blocos, as
réplicas de tempo das estratégias determinísticas podem parar em k; as estratégias SR seguem até 15 sementes. A regra
olha apenas a largura dos intervalos, nunca as estimativas dos efeitos. A decisão é registrada no `docs/06` antes de
qualquer estimativa de efeito ser examinada. Com blocos atômicos, a regra conta sessões e blocos por sessão (tabela
`regra_sessoes`; [emenda](09-emenda-blocos-atomicos.md), DEC-073).

## 8. Controle de qualidade e valores atípicos

Invariantes conferidas antes de qualquer modelo: tempos positivos; `kernel_time_per_sim_s ≤ time_total_s`;
`repetitions ≥ 1`; `n_compared > 0` nas linhas de acurácia; checksum igual entre repetições e entre nós para a
mesma combinação determinística. Atípico: `|log T − mediana da célula| > 3,5 MAD` **e** desvio relativo acima de 1%.
Atípicos são marcados e investigados, nunca removidos; a análise mostra o resultado com e sem eles.

## 9. Seleção para investigação dirigida (fase 4 sob demanda)

Uma combinação entra na lista de investigação se: (a) tiver atípico pela seção 8; (b) CV dentro da célula acima de
1%; (c) reprovar com valores não finitos ou saturação; (d) mudar mais de 10 posições na ordenação entre nós. Para cada
lote, sortear o mesmo número de combinações normais como controle (semente 20261112). A lista é gerada por código e
versionada antes de rodar a investigação.

## 10. Critérios de conclusão

Cobertura (toda célula com as execuções válidas planejadas ou resultado final declarado); validade (taxa de inválidas
por tratamento abaixo de 5%, ou investigada); estabilidade (sem limitação de potência ou temperatura nas execuções
usadas; sentinelas sem deriva acima de 0,5% entre sessões); precisão (seção 7); integridade (partes e `MANIFEST`
conferidos, desenho, commit, binários e imagem iguais em todas as sessões); fidelidade (toda estratégia com
aprovação final); reprodutibilidade (um clone limpo refaz tabelas e figuras idênticas).

## 11. Contrato de dados (lido pela análise)

The original consolidation command belongs to protocol revision `c216ebc`. The [ReproHPC guide](reprohpc-integration.md#verify-and-analyze) gives the entry point for verified receipts from current campaigns.

Entrada: `runs_all.csv`, `validation_all.csv` (investigações), `evolution_all.csv` e `sentinels_all.csv`, produzidos
pela consolidação dos recibos verificados. Colunas novas do esquema v2 em `runs.csv`:

| Coluna | Significado |
|---|---|
| `valid`, `invalid_reasons` | regra única de validade (seção 3) |
| `status` | `ok`, `failed`, `timeout`, `failed_final`, `censored`, `resource_unavailable`, `domain_unsupported` |
| `retry_reason` | motivo da repetição (`sm_clock`, `contaminated`, …) ou vazio |
| `repetitions` | repetições internas da simulação na região medida |
| `kernel_time_per_sim_s`, `kernel_time_per_sim_min_s`, `kernel_time_per_sim_max_s` | mediana, mínimo e máximo por repetição |
| `final_checksum` | checksum do estado final calculado na GPU |
| `energy_region_mj`, `energy_region_s` | contador de energia NVML nas fronteiras da região |
| `power_instant_max_mw` | maior potência instantânea na região |
| `acc_*`, `acc_q_*` | métricas de fidelidade do campo principal e do campo q (Fletcher); inclui `n_compared` |
| `acc_criterion_pass`, `acc_criterion_metric` | aprovação pelo critério da seção 2 |

## 12. Saídas

Uma execução da análise grava em `results/processed/<id>/`, com `inputs.json` (identificadores dos dados brutos e
hashes dos `MANIFEST`), o hash deste plano, o commit da análise e as tabelas e figuras F1–F7, T1–T3 e o relatório de
controle de qualidade. Sementes fixas; nenhum passo manual.
