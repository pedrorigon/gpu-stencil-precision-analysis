# 05 — Protocolo proposto de métricas, instrumentação e validação

> **Fontes:** slides 9–11 da [`Etapa 1 atualizada`](references/oficiais/etapa-1-atualizada.pdf) e Aulas 4, 6, 7, 9 e 10.
> **[ETAPA 1]**: nome/definição apresentados; **[PROPOSTA]**: procedimento de implementação ainda não validado.
> **Status:** protocolo **a especificar/validar em código**, não afirmar que a instrumentação já foi implementada.

## 1. Princípios gerais
Toda métrica deve indicar: **nome, objeto, unidade, direção de preferência (HB/LB/NB), intervalo de medição, instrumento, fórmula, tratamento de dados ausentes, erros conhecidos e verificação da implementação**.

Estabelecer a unidade experimental: `(application, gpu, strategy, workload, replicate)` e seu `run_id` único. `strategy` precisa identificar a precisão **de armazenamento, cálculo, acumulação** e a política de conversão/arredondamento. Comparar somente estados finais fisicamente equivalentes.

### Invariantes gerais
- `run_id`, UTC/local timestamp com timezone, ordem efetiva, hash da entrada, versão de código, compilador/flags, driver, runtime CUDA, UUID da GPU, tamanho grid, iterações, parâmetros físicos, estado do controlador de frequência, logs de sucesso/erro.
- Todos os dados brutos imutáveis; processos de análise criam dados derivados em novas pastas.
- Toda medição de tempo termina após garantir conclusão da operação relevante; sem sincronização adequada, tempo de lançamento no host **não** mede duração real GPU.
- Não confundir precisão instrumental com validade científica.

## 2. Métricas de desempenho (slide 9)

### 2.1 Tempo total — `total_time_s` [LB]
**[ETAPA 1]:** `T = t_final − t_inicial` (segundos), “tempo total necessário para executar a aplicação”.

**[PROPOSTA]:** medir tempo decorrido no host com relógio monotônico, definindo início/fim e operações incluídas. Recomenda-se uma medida **end-to-end** (preparação/alocações, cópias, computação, sincronização, transferências finais e outras atividades especificadas) e uma medida separada de região computacional, para evitar atribuir overhead não declarado aos kernels. Se I/O de disco for excluído, não chamar a métrica de execução integral sem qualificador.

**Validar:** janela deve abarcar conclusão GPU e registrar custo do monitor; ao alterar a precisão, **não** alterar o início/fim da janela. Registrar `T>0` e unidades com resolução suficiente.

### 2.2 Tempo de kernels — `kernel_sum_s` e `gpu_region_elapsed_s` [LB]
**[ETAPA 1]:** soma dos tempos individuais: `T_kernel = Σ_k t_kernel,k`.

**[PROPOSTA]:** capturar durações com CUDA Events ou profiler conforme o caso. **Distinguir** `kernel_sum_s` (soma de durações) do tempo decorrido da região GPU (`gpu_region_elapsed_s`) quando houver kernels concorrentes ou sobreposição; somas não necessariamente equivalem a duração de parede. Se instrumentação de eventos individuais alterar o desempenho, comparar com medição menos intrusiva.

**Validar:** número de invocações, streams, sincronização, possíveis erros CUDA, repetição de eventos e overhead; verificar se a soma não foi presumida erroneamente igual a `T_total`.

### 2.2.1 Tempo de kernels por simulação no desenho integrado — `kernel_time_per_sim_s` [LB] (DEC-041)
**[IMPLEMENTADO, validação na tupi1 pendente de registro]:** com `--min-region-s S` (2 s no desenho completo), o binário
repete a simulação inteira do mesmo estado inicial (restaurado fora dos eventos CUDA) até a soma dos tempos de kernel
chegar a `S`; cada repetição tem o próprio par de eventos. `kernel_time_per_sim_s` é a **mediana** das repetições
(`_min_s` e `_max_s` ao lado) e é a métrica primária da análise (docs/09); `kernel_region_s` continua sendo a primeira
repetição (a medição de antes) e `kernel_region_total_s`, a soma. Motivo: regiões de décimos de segundo tinham poucas
amostras NVML e energia ilegível. As repetições produzem o mesmo estado final bit a bit (conferido pelo checksum e por
`tests/correctness/test_repetitions_and_samples.py`).

### 2.2.2 Energia da região — `energy_region_mj` [LB] (DEC-041)
**[IMPLEMENTADO]:** contador de energia da NVML lido logo antes do primeiro lançamento e logo depois da sincronização
do último, na thread principal, com a GPU ociosa e fora das janelas de tempo (a leitura leva de 1 ms a dezenas de ms e,
feita durante cópias e alocações, as atrasava; DEC-031). Por simulação: `energy_region_mj / repetitions`, incluindo as
restaurações curtas entre repetições. **[PENDENTE]:** a duração mínima em que o contador é confiável (experimento M1,
carga constante de 60 s ou mais); até lá, a análise trata a energia como descritiva.

**[VALIDADO · piloto do V14]** No passo `841694.60` do `tupi2`, sob a trava pareada de 10.251/2.490 MHz, três cargas
estáveis rodaram com regiões de 0,1 a 60 s, três vezes cada, em ordem embaralhada e com amostras de potência a cada
20 ms. As cargas foram Fletcher FP32 (cerca de 308 W), Fletcher FP64 (121 W) e HotSpot3D FP32 (155 W). A diferença
mediana entre o contador e a integral da potência foi de até 2,4% com 10 s, 1,2% com 30 s e 0,5% com 60 s. Com 2 s,
ficou entre −2,1% e +34%, e abaixo de 1 s chegou a centenas de por cento. A potência média pelo contador estabiliza a
partir de 5 s. As regiões de 2 s do protocolo dos X não sustentam energia por ponto-passo sem um protocolo próprio. Pela DEC-085, o R5 e os X passam a regiões de 30 s, e tempo e energia saem dos mesmos ensaios.
Pela DEC-084, a energia só vem de regiões de pelo menos 30 s, com concordância de até 2% entre contador e integral em cada ensaio. Nos 27 ensaios de 30 e 60 s, a maior diferença foi 1,33%; com 10 s, chegou a 3,82%. O piloto se repete sob o orçamento de potência no Grace. O roteiro é
[`energy-counter-pilot.sh`](../validations/_tools/energy-counter-pilot.sh), e o manifesto da saída tem SHA-256
`039005618f47ea40caad2d216b562ddbda4b11fb2fe4a44345442a406a813829`.

**[VALIDADO · piloto do V14 sob o orçamento, DEC-084]** No `grace2` (L40S, `842926`), sob a trava de 2.490/9.001 MHz registrada pelo smoke do orçamento e com o limite de 350 W, três cargas rodaram regiões de 5, 10, 30 e 60 s, três vezes cada, em ordem embaralhada e com amostras a cada 20 ms: Fletcher FP32 em 376³ e HotSpot3D FP32 em 1024²×8, no limite de potência, e Fletcher FP64, abaixo dele. As 18 regiões de 30 e 60 s ficaram dentro de 2% entre contador e integral (máximo 1,27%), e a regra da DEC-084 vale sob o orçamento. Com 5 s, as cargas limitadas chegaram a 2,56%. O tempo de kernel por simulação variou 0,16% entre regiões no Fletcher FP32 e 0,06% no FP64. No HotSpot3D FP32, cujo clock oscilou entre 825 e 2.325 MHz, a mediana variou 4,1%: as três regiões seguidas dessa carga (ordens 28 a 30, até 72 °C) ficaram em 201 a 203 ms, e as outras nove em 194,7 a 198,1 ms, de 5 a 60 s. A variação acompanha o histórico térmico, não a duração da região. Diagnóstico, sem papel confirmatório. O roteiro é [`energy-counter-pilot-grace.sh`](../validations/_tools/energy-counter-pilot-grace.sh), a verificação é [`energy-counter-check.py`](../validations/_tools/energy-counter-check.py), registrada antes do fim da coleta, e o manifesto da saída tem SHA-256 `45888a1fb62764f5d3bab944803fb67216600c12ea1a1ed96a80d6b96928f055`, igual nas cópias local e do PCAD. [Veredito](../validations/results/energy-counter-pilot/grace2-842926/)

### 2.2.3 Validade de uma medição (DEC-041)
Uma regra única (`applications/integration/rowstate.py`), gravada em `runs.csv` (`valid`, `invalid_reasons`) e usada pelo
executor, pela cadeia de jobs e pela análise: inválida com status diferente de `ok`, contaminação (outro processo de
computação na GPU), clock SM fora da trava (mínimo ≠ máximo ≠ trava), clock de memória variável, limite de potência
diferente do esperado ou região abaixo de 95% de `min_region_s`; **desconhecida** (conta como inválida) sem amostras
NVML ou sem resposta do `nvidia-smi` sobre a concorrência. Falhas do instrumento repetem na sessão; falhas do
tratamento voltam uma vez e depois ficam finais (`censored`, `failed_final`); memória insuficiente e domínio não
suportado são resultados da combinação, não falhas.

### 2.3 Tempo de transferências — `copy_h2d_s`, `copy_d2h_s` etc. [LB]
**[ETAPA 1]:** `T_copy = Σ_i t_copy,i`.

**[PROPOSTA]:** discriminar **H2D, D2H, D2D** quando existirem; registrar contagem, bytes, API síncrona/assíncrona e stream. A soma de tempos de transferências pode **se sobrepor** aos kernels; não calcular “tempo não coberto” por subtração sem verificar concorrência.

**Validar:** fluxo de dados e total de bytes correspondentes à estratégia, não apenas payload teórico de arrays; considerar buffers/temporários e overhead de conversão.

### 2.4 Throughput — `throughput_msamples_s` [HB]
**[ETAPA 1]:** número de amostras processadas por segundo, apresentado em milhões de amostras/s.

\[
\operatorname{MSamples/s} = \frac{N_{\text{samples}}}{10^6\ T_{\text{denominator}}}
\]

**[PENDENTE]** definição operacional de `sample` e do denominador (slide 9 indica tempo total). Uma aproximação adequada para stencil é **número de pontos efetivamente atualizados em todos os timesteps**, com definição por aplicação e tratamento explícito de halos/bordas/múltiplos campos. Manter `total_samples` e `T` brutos.

**Validar:** não incluir atualização inexistente em padding; não comparar o mesmo número de samples de Fletcher e HotSpot3D como se fosse igual trabalho aritmético/físico.

### 2.5 Speedup relativo ao FP64 — `speedup_fp64` [HB]
\[
S_{p,g,w,a} = \frac{T_{\mathrm{FP64},g,w,a}}{T_{p,g,w,a}}
\]

Mesma **aplicação a, GPU g, workload w e janela temporal**. `S>1`: menor tempo da variante p; `S<1`: regressão. Registrar versão FP64 (nativa ou emulada). Speedup contra FP64 é distinto de ganho contra FP32. Não misturar tempos de GPUs diferentes no denominador.

**Estatística:** preferir contrastes definidos no DoE; não calcular IC simplesmente dividindo limites de ICs individuais. Para tempos pareados, explorar razão por par/bloco; para independentes, método adequado com incerteza; explicitar método e pressupostos.

## 3. Métricas de recursos (slide 10)

### 3.1 Memória de pico GPU — `gpu_used_peak_bytes` [LB ou contextual]
**[ETAPA 1]:** `M_peak = max_t M_used(t)` usando NVML; converter unidades cuidadosamente (`bytes` base; GiB = bytes/2^30).

**Limites:** memória NVML pode incluir contexto CUDA, caches/driver e outros processos; monitor amostrado pode não capturar pico instantâneo. Guardar baseline `M_idle`, janela e intervalo de amostragem. Complementar por métricas de alocação **específicas da aplicação** (alocações CUDA, `cudaMemGetInfo` sob condições controladas ou contador próprio), diferenciando essas métricas do uso total do dispositivo.

**Validar:** confirmar idle/isolamento, identificador do dispositivo e impacto de resolução temporal; não concluir redução exata de bytes de arrays apenas pelo pico NVML.

### 3.2 Redução de memória — `memory_reduction_fraction` [HB]
\[
R_M = 1-\frac{M_{\mathrm{peak},p}}{M_{\mathrm{peak},\mathrm{FP64}}}
\]

Multiplicar por 100 para percentual. Mesma GPU, aplicação, workload, referência e metodologia de pico. Pode ser negativa se variante reduzida consome mais memória por conversões/buffers.

### 3.3 Utilização NVML — `gpu_util_pct` [NB/contextual]
**[ETAPA 1]:** percentual de utilização da GPU reportado na janela NVML (por exemplo, `nvmlDeviceGetUtilizationRates`).

**Significado:** fração do período amostral com trabalho GPU, **não** ocupação média de SM, throughput FP ou eficiência do kernel. Não converter arbitrariamente em `T_busy/T_total` medido pela aplicação sem evidência da equivalência das janelas. Registrar sequência temporal, período de amostragem, média/intervalo, e se amostragem cobre todo o evento.

**Validação:** workloads curtos podem não oferecer amostras suficientes; se faltar dado, marcar NA. Utilizar Nsight Compute/Systems apenas para diagnósticos separados (com possível efeito de sonda), se disponíveis.

## 4. Métricas de acurácia (slide 11)

### 4.1 Referência numérica `x_ref`
**[ETAPA 1]:** FP64 nativo/emulado. **[PROPOSTA]** usar FP64 nativo da GPU quando possível e validar contra método independente/caso conhecido. Uma referência discretizada FP64 **não é solução analítica exata**, nem garante correção física.

Preservar arrays finais e checkpoints de referência, com formato, indexação, ordem de armazenamento, endianness, metadados, hash, parâmetros e timestep. **Não converter FP64 para FP32 antes do cálculo do erro global**.

### 4.2 Erro L2 relativo `relative_l2_error` [LB]
\[
E_{L2} = \frac{\sqrt{\sum_i (x_{p,i}-x_{ref,i})^2}}{\sqrt{\sum_i x_{ref,i}^2}}
\]

Comparar pontos representando a mesma quantidade física; acumular diferenças e normas em precisão suficiente (idealmente FP64). **Caso denominador = 0 ou muito pequeno:** documentar política; apresentar erro absoluto também, não substituir silenciosamente por divisão com epsilon arbitrário.

**Validar:** testes onde `x_p==x_ref` dão zero; diferença pontual controlada permite checagem manual. Tratar NA/NaN/Inf explicitamente e não descartar células problemáticas sem registro.

### 4.3 Distância ULP `ulp_distance` [LB]
**[ETAPA 1]:** distância entre dois valores na ordem dos representáveis da precisão p, comparando `x_p` e a referência FP64 **arredondada para p**.

**[PENDENTE] Convenção crítica:** definir para cada formato (FP32, FP16, BF16, FP8/FP4, se houver): codificação e ordem numérica dos bits, sinal negativo, `+0/-0`, subnormais, overflow/underflow, infinitos e NaNs; política de `round_p`, saturação/flush-to-zero, tratamentos não IEEE. Para precisão mista, definir p pelo **tipo de armazenamento da saída**, não automaticamente pelo tipo de acumulação.

**[PROPOSTA]:** guardar histograma, mediana, p95/p99 e máximo de ULP das células válidas, além de contagem de casos especiais. Não apresentar uma única “ULP global” sem agregador especificado. ULP=0 **não implica** erro FP64 original zero se a referência foi arredondada para p.

### 4.4 Erro máximo absoluto `absolute_max_error` [LB]
\[
E_{max}=\max_i |x_{p,i}-x_{ref,i}|
\]

Registrar também localização do máximo (índice, coordenadas físicas) e valor de referência; cuidado com escala/unidade da grandeza, pontos de fronteira e exceções numéricas. Funciona como complemento ao erro global.

### 4.5 Evolução temporal do erro `relative_l2_error_at_step` [LB]
\[
E(t_k)=\frac{\|x_p(t_k)-x_{ref}(t_k)\|_2}{\|x_{ref}(t_k)\|_2}
\]

**[PROPOSTA]:** comparar checkpoints sincronizados em timesteps idênticos; não medir apenas o último estado e chamá-lo de evolução. Registrar custo/overhead das cópias de checkpoints: perfis para **acurácia** podem ser executados separadamente dos perfis para **desempenho** quando a extração perturbar tempos.

**[DEC-041, desenho integrado]:** nas linhas de acurácia, depois da região medida e do NVML, o mesmo processo roda uma
simulação extra, sem medição, que grava amostras do campo (três planos completos e o volume a cada ⌈maior dimensão/32⌉
pontos) a cada 1/10 dos passos; a referência FP64 grava as mesmas amostras no modo validate. O executor compara cada
amostra com a da referência no mesmo passo (`evolution.csv`, por campo: `temperature`; `p` e `q` no Fletcher) e confere
que a simulação extra terminou no estado medido (`acc_checksum_match`). As métricas valem para o conjunto amostrado.

## 5. Validação científico-numérica

### Adequação para o artigo de caracterização (DEC-050, R1)

O comparador registra RMSE, norma L2 e média do erro assinado. Para o Fletcher, o cálculo de adequação
usa o interior definido pelo descritor de cada campo, sem o halo e a camada absorvente. Para o HotSpot3D,
usa o campo térmico completo e mantém o erro máximo em K entre os diagnósticos. As colunas do critério
anterior continuam identificando as avaliações feitas segundo a DEC-046.

A coleta `applications/integration/collect_refinement.py` compara três níveis FP64 com o mesmo tempo final.
No Fletcher, divide o campo de cada nível temporal pela amplitude que resulta da convenção de injeção
da fonte (DEC-024). No piloto do HotSpot3D, refina x e y por fatores 3 e 9, com quatro camadas fixas
e a mesma condição inicial suave amostrada em centros coincidentes. As comparações espaciais usam o
passo da referência temporal mais fina.

`analysis/numerical/adequacy.py` estima a ordem com diferenças em RMSE sobre os mesmos pontos.
A extrapolação exige diferenças decrescentes acima de 32 ε de FP64 vezes a maior amplitude RMS
de referência e cosseno de pelo menos 0,95 entre diferenças consecutivas. Esses parâmetros ficam na
proveniência. A estimativa do erro de discretização combina as correções de Richardson como vetores,
incluindo o produto interno entre elas. Cancelamentos abaixo da resolução desse cálculo ficam indeterminados.
O valor obtido estima o erro da discretização estudada, com incerteza por termos de ordem superior.

Para cada campo, κ é o RMSE de precisão dividido pelo RMSE de discretização, com limiar 0,1.
O pareamento exige a mesma carga, o mesmo suporte e o SHA-256 do estado FP64 correspondente.
No Fletcher, a decisão da execução exige ambos os campos. Ausência de métrica, referência incompatível
ou falta de convergência deixam a decisão indeterminada. Valores não finitos no candidato reprovam a
adequação quando a referência é finita. A validade das medições de tempo é registrada independentemente.

**[PENDENTE]** O piloto térmico estima discretização no plano e no tempo para a configuração de camadas fixas.
As cargas históricas de ruído sintético usam entradas indexadas pela malha. Um refinamento espacial
equivalente precisa de entradas comuns no espaço físico. No Fletcher, a camada de velocidades aleatórias
e a injeção pontual também precisam de tratamento físico comum para o refinamento. Estimativas só no tempo
permanecem como diagnóstico. As métricas físicas e a dinâmica do erro entre sementes dependem de coletas
com os observáveis correspondentes.

### 5.1 Corretude de implementação
- Entradas e formatos idênticos, mesma discretização e coeficientes físicos; tipos e arredondamentos declarados.
- Buffers e troca de estados corretos após timesteps ímpares/pares; output final corresponde ao estado desejado.
- Atualização das bordas/halos e divisão de blocos coerentes, inclusive dimensões não múltiplas do tile.
- Índices válidos; sem leitura não inicializada; verificações CUDA de lançamento e sincronização; reproduzir casos pequenos em CPU.
- Verificar FMA, `fast-math`, reduções, determinismo e bibliotecas caso alterem comparabilidade.

### 5.2 Validade física
**HotSpot3D:** avaliar sinal/tendência da evolução térmica, contornos, coeficientes e passo temporal de acordo com o modelo efetivo; não exigir conservação de energia global se o modelo incluir fonte/termostato/trocas que a violem.

**Fletcher:** avaliar consistência do esquema de ondas, contornos/absorção, parâmetros físicos, passo de tempo e condições de estabilidade efetivas; não impor um limite numérico “universal” sem derivação da discretização e do caso.

### 5.3 Testes de sanidade de instrumentação
| Teste | Resultado esperado, sem inventar limiar |
|---|---|
| Dormir/aguardar sem GPU ativa | Medida host cresce, atividade GPU deve refletir cenário e resolução |
| Kernel repetitivo controlado | Tempo GPU positivo e estável o suficiente para comparação de métodos |
| Transferência conhecida de bytes | Contagem de H2D/D2H bate com chamadas e parâmetros |
| Execução com e sem monitor | Diferença permite estimar efeito da instrumentação |
| Mesmo workload FP32 repetido | Times variam de forma explicável e metadados acompanham observações |
| Falha CUDA proposital em teste isolado | Execução é registrada como falha, sem contaminar resultados válidos |
| FP64 vs FP32 em grid pequena | Referência/erros reproduzidos por teste independente quando disponível |

### 5.4 Auditoria de artefatos
Dado de saída → hash → métricas → figura/tabela → discussão; cada etapa precisa indicar scripts e versão. Resultados negativos, outliers e configurações inválidas não são omitidos.

## 6. Tratamento estatístico e DoE
**[ETAPA 1]:** 20 execuções independentes, outliers IQR/Tukey e IC95% t Student por configuração. **[AULA 7]:** replicação, aleatorização, independência, interações e pseudorreplicação.

**[PROPOSTA] Procedimento**:
1. Rodar piloto com semente e ordem aleatorizada; investigar variabilidade temporal, aquecimento e deriva de clocks (executado em 31/10: ver docs/06, DEC-020 e DEC-021).
2. Distinguir replicação independente de amostras coletadas dentro da mesma execução.
3. Conservar dados brutos; detector IQR = `Q1 − 1,5 × IQR`, `Q3 + 1,5 × IQR`; *flag*, não apagamento.
4. Aplicar IC t para média se inferência e pressupostos permitirem. IC t simples: `x̄ ± t_(1−α/2,n−1) s/√n`, para observações independentes aproximadamente adequadas; não interpretar n fixo como garantia de validade.
5. Comparar tratamentos por diferenças/razões com desenho adequado; interpretar efeitos e interações e, quando fizer sentido, modelos lineares/ANOVA com diagnóstico de resíduos.
6. Relatar método, amostras válidas, faltantes e anômalas, valores centrais, dispersão e incerteza; evitar somente “melhor execução”.

## 7. Exibição dos resultados e trade-off
Recomendação inicial de figuras (a produzir **apenas com dados medidos**):
- Tempo total e speedup por precisão × workload, com IC ou distribuição observada;
- Durações de kernel e transferências (sem presumir aditividade);
- Scatter `speedup` × `relative_l2_error`, destacando variantes inválidas e compromisso;
- `relative_l2_error_at_step` por estratégia; pontos de checkpoints claros;
- Pico NVML e memória contabilizada pela aplicação, apresentados **separadamente**;
- Ordem das execuções × tempo/temperatura/frequência para analisar variabilidade.

Regras da Aula 13: eixos/unidades e origem claros, não ocultar incerteza, não exagerar diferenças com barras truncadas ou múltiplos eixos Y, documentar ausência de dados e distinguir **resultado experimental de ilustração**.

## 8. Pendências de definição antes da implementação
Estado em 31/10/2026 (implementado, aprovação humana pendente; detalhes em `docs/06`):
- Fronteiras precisas de medição total, denominação e conversões incluídas — `experiments/schemas/README.md`
  (DEC-007; Fletcher, DEC-019);
- Ferramenta e método concreto de perfilamento/eventos CUDA, disponibilidade de NVML e sampling — DEC-007, DEC-008;
  efeito de sonda ainda **pendente**;
- Política operacional de contagem de `sample` em Fletcher/HotSpot3D — DEC-025;
- Formato de armazenamento e política de ULP por tipo — DEC-004, DEC-010;
- Verificação física e limites de erro de cada problema — `test_fletcher_physics`, testes analíticos do HotSpot3D,
  DEC-024 (critério principal do Fletcher: tolerância de `compare_fp.py` com o máximo global, junto com o limite de discretização);
- Alocação/memória de aplicação versus memória NVML — DEC-008, DEC-027 (`app_device_bytes`, `cudaMemGetInfo` e
  pico NVML separados; redução em relação ao FP64 nas duas contagens; memória do host; banda das cópias; tráfego
  mínimo e banda efetiva dos kernels; tráfego medido com o Nsight Compute **pendente** de acesso aos contadores);
- Estratégia de IC/estimativa de speedup e quais dados são pareados/blocados — `analysis/factorial/run.R`
  (execuções independentes; IC da razão de médias pelo método delta na escala log, Welch); desenho principal
  **pendente** (DEC-009);
- Quais dispositivos e precisões serão de fato suportados — DEC-004, DEC-005 (FP4 inviável; FP8 com conversão de
  hardware só na Ada).

Documentar aprovação e evidências em [`06-decisoes-e-pendencias.md`](06-decisoes-e-pendencias.md).
