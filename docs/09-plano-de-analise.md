# 09 — Plano de análise do fatorial

**[ETAPA 1]** Perguntas e métricas partem da proposta vigente. **[PROPOSTA]** Este plano e sua [especificação executável](../experiments/precision-tradeoff/analysis-plan.json) acompanham o [pré-registro confirmatório](../lab-notebook/precision-tradeoff/preregistration.qmd). O desenho final depende do piloto R5.

## 1. Perguntas, hipóteses e contrastes

Perguntas derivadas dos objetivos da Etapa 1 (slide 4). Cada hipótese tem um contraste e uma figura.

| Pergunta | Hipótese ou estimativa | Contraste | Figura |
|---|---|---|---|
| Q1. Quanto cada estratégia custa em relação ao FP64 e ao FP32? (objetivos 1 e 2) | Estimativa: razão de médias geométricas do tempo de kernels por simulação, `R = T(s)/T(ref)`, por carga e nó, com IC de 95%. “Mais rápida” só quando o IC inteiro fica abaixo de `1 − SESOI`. | `s` contra `fp64` e contra `fp32`, mesma carga e nó | F1 |
| Q2. Quanto cada estratégia degrada o resultado? (objetivo 3) | H2a: o erro cresce com o número de passos (inclinação positiva de `log E(t_k)` em `log k`). H2b: a aprovação segue o critério da aplicação. | Curvas E(t_k) por estratégia; aprovação por estratégia e carga | F4, T2 |
| Q3. O efeito depende da carga e do nó? (objetivo 4) | H3: o ganho relativo do armazenamento compacto cresce quando a carga sai da L2 (regime de memória). H4: a ordenação das estratégias por custo é a mesma nos dois nós. | H3: interação estratégia × carga, razão nas cargas grandes contra as pequenas. H4: τ de Kendall entre nós. | F5, F6 |
| Q4. Qual o compromisso custo × fidelidade? (objetivo 5) | Estimativa: fronteira de Pareto por carga e nó. | Dominância (custo e erro) | F3 |
| Q5. O que falha e por quê? (H5 do `docs/02`) | Relato completo: falhas finais, censuradas, memória insuficiente, domínio não suportado, valores não finitos. | — | T3 |
| Q6. Qual o efeito de cada dimensão da estratégia? | Estimativa por contrastes em pares que diferem numa só dimensão (arredondamento, armazenamento, cálculo, acumulação, escala, forma de atualização, unidade). | Pares gerados do `strategy-catalog.json` | F7 |

A D1 define Q1 como estimativa primária, H2b e H3 como confirmatórias, com H3 restrita ao HotSpot3D, e H4 e os desfechos como descritivos. H2a, Pareto e os contrastes de uma dimensão permanecem análises descritivas quando os dados permitem. Relacione a ordenação entre nós à trava observada `gpu_lock_mhz`.

## 2. Métricas

- **Primária de tempo:** tempo de kernels por simulação, `kernel_time_per_sim_s` = mediana dos tempos por repetição
  interna da região medida (DEC-041). Vazão derivada: `cell_updates / kernel_time_per_sim_s`.
- **Secundárias:** `time_total_s` (definição de cada aplicação, apresentada separada por aplicação); energia por
  simulação `energy_region_mj / repetitions` (só nos ensaios elegíveis da seção 6); potência média; memória de pico.
- **Fidelidade:** `relative_l2_error`, `max_abs_error`, `max_abs_error_rel_running_plane_max` (Fletcher, malha
  inteira, só registro), `max_abs_error_rel_running_plane_max_interior` (Fletcher, domínio físico), ULP; aprovação:
  HotSpot3D `max_abs_error ≤ 0,001 K`; Fletcher `max_abs_error_rel_running_plane_max_interior ≤ 0,1` nos campos p e
  q (DEC-046: o critério de `compare_fp.py` sem o halo e a camada absorvente, onde a referência tem valores ínfimos).
- **Evolução do erro:** métricas nas amostras do campo a cada 1/10 dos passos (`evolution_all.csv`).

A DEC-050 define um protocolo de adequação para o artigo de caracterização. Sua reanálise tem saídas próprias
e registra os resultados da DEC-046 conforme gravados na campanha. Ver a seção de adequação em `docs/05`.

## 3. Regra de validade (única, gravada pelo executor)

Uma execução entra na análise de desempenho só com `valid = true`, invariantes de tempo satisfeitas e uma publicação que o ReproHPC aceitou. A coluna `invalid_reasons` traz os motivos:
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

- Por nó e aplicação, ajustar em logaritmo os efeitos de célula (estratégia × carga). Com vários blocos atômicos por alocação, usar intercepto de sessão, interação sessão × célula e bloco dentro de sessão. Os contrastes usam os graus de liberdade da interação. Com uma sessão por bloco, o modelo de bloco combina os dois efeitos. [Emenda aprovada](09-emenda-blocos-atomicos.md)
- Usar o IC de 95% para diferenças e de 90% para equivalência dentro da SESOI de ±5%. Para H3 usar o limite superior do IC de 95% abaixo de 1, conforme o pré-registro. H2b exige todos os campos e sementes previstos no escopo. D8 mede acurácia no bloco 1 e nas estratégias SR.
- Usar 10.000 reamostragens de sessões quando há blocos aninhados e de blocos quando cada bloco ocupa uma sessão. A semente é `20261111`. Comparar a análise principal com todas as tentativas válidas, sem atípicos marcados e sem o bloco 1.
- Aplicar Benjamini–Hochberg com q = 0,05 aos contrastes exploratórios. Os testes exploratórios pareados respeitam a unidade independente de reamostragem.

## 6. Energia

Energia só é resultado depois do experimento de validação na tupi1 (DEC-041, M1), que fixa a duração mínima
`energy_min_region_s`. Até lá, os números de energia são descritivos. A temperatura inicial entra como covariável.

**Emenda de 03/12/2026 (DEC-084 e DEC-085).** O V14 fixou a regra sob a trava fixa (`tupi2`) e sob o orçamento de
potência (`grace2`): a energia de um ensaio só é elegível quando a região durou pelo menos 30 s e o contador NVML
concordou com a integral da potência amostrada (`nvml_energy_integrated_region_mj`) dentro de 2%. O plano da análise
guarda os dois limites (`energy.min_region_s` e `energy.max_counter_integral_gap`), e a tabela `energia_elegibilidade`
conta as exclusões por motivo. O R5 e os X medem regiões de 30 s. No piloto R5, a energia elegível passa pelo mesmo
modelo misto e pela mesma regra de sessões que o tempo, em tabelas próprias (`regra_sessoes_energia`).
A tabela descritiva `clock_potencia_alocacao` dá, por célula e alocação, duas medianas: a do clock SM alcançado e a da
potência média pelo contador, `energy_region_mj / energy_region_s`. O clock SM alcançado de cada ensaio é a média das
amostras NVML da região medida (`nvml_sm_clock_mean_mhz`). A consolidação recalcula esse valor a partir de
`nvml_samples.csv` e exige que a recontagem reproduza o número de amostras e a faixa de clock que o executor
resumiu. A tabela atende ao protocolo do R5 e não entra na regra de dimensionamento.

**Emenda de 04/12/2026 (DEC-088).** No piloto, a regra de sessões da energia exige a mesma cobertura do tempo: três
alocações, cada uma com dois blocos completos medidos. Um bloco que perdeu linhas de energia pela regra da DEC-084
continua no ajuste com as linhas elegíveis. No R5 do `tupi2`, o contador ficou acima da integral nos 108 ensaios
(mediana de +1,19%), e cinco ensaios passaram de 2%. A cobertura anterior exigia blocos completos de energia elegível.
Com ela, nenhuma alocação desse nó tinha dois blocos, e a energia ficava sem regra.

**Emenda de 05/12/2026 (DEC-090).** A conferência da DEC-084 passa a usar a integral da potência instantânea
(`NVML_FI_DEV_POWER_INSTANT`), amostrada junto com a média. O executor integra `power_mw`, que nas GPUs Ampere e
posteriores é a média de 1 s da NVML. Ela atrasa no início da região e subestima a energia em cerca de meio segundo da
potência da região. No R5, o contador ficou acima dessa integral em +1,19% no `tupi2` e +0,47% no `grace2` (medianas).
Com a potência instantânea, as medianas ficaram em +0,02% e 0,00%, e os 216 ensaios, entre −0,92% e +0,92%. A
consolidação recalcula as duas integrais a partir de `nvml_samples.csv` e exige que a da média reproduza a do executor.
Em seguida, grava a instantânea em `nvml_energy_integrated_instant_region_mj`. Sem leitura instantânea em todas as
amostras da região, a linha é conferida com a integral do executor, e `integral_fonte` registra a origem. O plano
guarda a escolha em `energy.integral`. O R5 mantém a regra com que foi registrado.

## 7. Réplicas

A meta é uma meia-largura relativa de 0,5% no IC de 95%. O piloto R5 usa pelo menos três sessões com dois blocos válidos cada, sob a mesma trava no mesmo nó. A tabela `regra_sessoes` usa as variâncias da interação sessão × célula e do resíduo para avaliar \(J\) e \(K\). Os 15 blocos atuais são uma prévia. Fixe \(J\), \(K\) e a semente no pré-registro antes de examinar efeitos confirmatórios.

## 8. Controle de qualidade e valores atípicos

Invariantes conferidas antes de qualquer modelo: tempos positivos; `kernel_time_per_sim_s ≤ time_total_s` (emendada
abaixo); `repetitions ≥ 1`; `n_compared > 0` nas linhas de acurácia; checksum igual entre repetições e entre nós para a
mesma combinação determinística. Atípico: `|log T − mediana da célula| > 3,5 MAD` e desvio relativo de pelo menos 1%.
A estimativa principal mantém os atípicos marcados. Uma sensibilidade informa o efeito da exclusão e a descrição inclui limites de Tukey.

**Emenda de 04/12/2026 (DEC-086).** A invariante de tempo compara a mesma simulação: `kernel_region_s ≤ time_total_s`.
As duas medidas vêm da primeira repetição, enquanto `kernel_time_per_sim_s` é a mediana de todas. Sob o orçamento de
potência, a primeira repetição do HotSpot3D nas cargas limitadas roda de 6 a 10% mais rápido que a mediana, antes de o
limitador se acomodar. Por isso, a regra anterior excluía linhas válidas: 19 das 108 no R5 do `grace2`. A mediana
continua conferida entre o mínimo e o máximo das repetições. A emenda vale para o R5 nos dois nós e para os X.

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

`planned.csv` enumera o plano inteiro, inclusive ensaios sem observação. `runs_all.csv` guarda tentativas com a aceitação do ReproHPC, e `evolution_all.csv` liga cada campo e passo ao ensaio e à tentativa. O [contrato de colunas](../analysis/factorial/columns.csv) registra tipo, unidade, origem e obrigatoriedade. O [esquema de artefatos](stencil-artifact-schema.md) descreve os arquivos de origem.

## 12. Saídas

A síntese publica tabelas T1–T3, indicadores, sensibilidades, diagnósticos e figuras F1–F7 sob `experiments-results/<id>/analyses/<sha256>/`. O manifesto identifica as decisões computadas, os códigos, o ambiente, os arquivos e a cobertura. A análise de adequação κ tem saídas descritivas próprias. A interpretação e as conclusões seguem a revisão no [diário](../lab-notebook/README.md).
