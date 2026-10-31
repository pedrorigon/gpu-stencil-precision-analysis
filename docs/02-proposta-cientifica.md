# 02 — Proposta científica vigente (Etapa 1 atualizada)

> **Fonte primária [ETAPA 1]:** [`../references/oficiais/etapa-1-atualizada.pdf`](../references/oficiais/etapa-1-atualizada.pdf) (14 páginas). Esta é a **versão atualizada**; substitui os slides antigos.  
> Conteúdo `[ETAPA 1]`: apresentado na proposta; `[PROPOSTA]`: ideia nova para a Etapa 2; `[PENDENTE]`: não validado.

## 1. Título e motivação — slides 1–3
**Análise de Desempenho e Acurácia de Estratégias de Precisão Numérica em Aplicações Científicas Baseadas em Stencil em GPUs NVIDIA**.

Motivação: crescimento de IA generativa/LLMs, interesse por formatos reduzidos e economia de processamento/memória, mas **aplicações científicas têm requisitos próprios de fidelidade numérica**. Investigar o compromisso entre custo computacional, uso de memória e qualidade da solução; **não assumir** que throughput teórico de Tensor Cores determina o desempenho de stencils.

O gráfico do slide 2 é de **throughput teórico relativo ao FP64** nas famílias Ampere/Hopper/Blackwell. É motivação, **não é resultado experimental deste trabalho**, nem implica que todas as GPUs de uma família ou todos os tipos de operação atingem o mesmo valor.

## 2. Objetivos — slide 4
**Objetivo geral [ETAPA 1]:** avaliar como estratégias de precisão numérica afetam desempenho e acurácia de aplicações científicas baseadas em stencil executadas em GPUs NVIDIA.

**Objetivos específicos [ETAPA 1]:**
1. Comparar formatos de precisão;
2. Quantificar ganhos de desempenho em relação ao FP64;
3. Medir degradação numérica por redução da precisão;
4. Avaliar comportamento em diferentes aplicações e arquiteturas;
5. Identificar compromisso entre desempenho e acurácia.

**Pergunta científica operacional [PROPOSTA]:** para cada aplicação, arquitetura e carga, quais estratégias de precisão oferecem melhoria de tempo e/ou memória **sem exceder limites de erro justificados para o problema**? Limites ainda precisam de definição e validação físico-numérica; não inventá-los.

## 3. Objeto e delimitação — slides 5, 6 e 8
| Aplicação | Natureza | Fonte apresentada |
|---|---|---|
| Fletcher | Propagação de ondas acústicas por malha tridimensional/stencil | <https://github.com/pedrorigon/fletcher_petrobras> |
| HotSpot3D | Difusão térmica sobre malha 3D/stencil | <https://github.com/HPC-FAIR/rodinia_3.1/tree/main/cuda/hotspot3D> |

Características declaradas no slide 6: **solvers iterativos**, desempenho sensível à **localidade de dados**, foco NVIDIA, FP64 **nativo/emulado** como referência numérica/de desempenho.

O slide 8 representa **entrada → processamento → saída**:
- Entrada: tamanho da grid 3D, condições iniciais, parâmetros físicos, número de timesteps, modelo de propagação TTI (quando aplicável ao Fletcher).
- Processamento: blocos/threads por bloco, representação numérica selecionada.
- Saída: grid numérica resultante, tempo, throughput, consumo de recursos, desvio em relação a FP64.

**Cuidado:** não presumir que parâmetros físicos e TTI de Fletcher sejam aplicáveis ao HotSpot3D. Não alterar parâmetros físicos ou condições de contorno para facilitar uma comparação sem registrar o motivo.

## 4. Plataforma e técnica — slides 7, 8 e 12
**Técnica [ETAPA 1]: medição**, justificada porque as implementações/GPU estão fisicamente disponíveis, e o objetivo é observar comportamento real das aplicações. Pipeline do slide 7: executar (aplicação + precisão + GPU + tamanho) → registrar (tempo, memória, metadados, saída) → calcular (speedup, MSamples/s, erro e estabilidade) → comparar (fronteira desempenho × acurácia).

| Ambiente previsto nos slides | GPU | Estado de uso |
|---|---|---|
| PCAD (`grace1,2`) | NVIDIA L40S, 48 GB | **[PENDENTE]** disponibilidade e configuração na hora de medir |
| PCAD (`tupi`) | NVIDIA GeForce RTX 4090, 24 GB | **[PENDENTE]** idem |
| Grid'5000 (cluster `chicoree`) | NVIDIA H200, 140 GB | **[PENDENTE]** conforme disponibilidade |

As características CPU/RAM detalhadas e hostname devem ser retiradas do slide 7 e **confirmadas em inventário automatizado na hora de cada campanha**, não reutilizadas como evidência de execução. A H200 é condicional. Os três ambientes não são experimentos intercambiáveis: estratificar por GPU/arquitetura.

## 5. Espaço experimental — slides 8 e 13
| Dimensão | Níveis apresentados |
|---|---|
| Aplicação | Fletcher, HotSpot3D |
| GPU | L40S, RTX 4090, H200* |
| Estratégia de precisão | FP64, FP32, BF16, FP16, FP8, FP4** |
| Problema | `Grid` (tamanho e demais parâmetros ainda a especificar) |
| Repetição | execuções `n ≥ k`; slide 13 explicita 20 execuções independentes |

`*` H200 conforme disponibilidade Grid'5000. `**` FP4 somente com suporte de hardware adequado. **[PENDENTE]** viabilidade por GPU e implementação concreta por tipo; não presumir um fatorial completo sem combinações inválidas.

**[PROPOSTA] Separar** precisão de armazenamento, computação e acumulação, bem como políticas de quantização/conversão; registra-se cada combinação como estratégia própria, porque os efeitos em banda, aritmética e erro diferem.

## 6. Métricas formalmente previstas — slides 9–11
### Desempenho
1. **Tempo de execução total**: `T = t_fim − t_ini`, incluindo o escopo de execução definido no slide; fixar fronteiras exatas na implementação.
2. **Tempo dos kernels**: soma de durações de kernels CUDA, com atenção à concorrência/sobreposição.
3. **Tempo de transferência**: soma das operações de cópia CUDA; separar por direção e incluir bytes.
4. **Throughput**: amostras processadas por segundo, no slide em **MSamples/s**; definir o conceito de amostra e contagem de atualizações da grid.
5. **Speedup relativo FP64**: `T_FP64/T_p`, **mesma aplicação, GPU, workload e escopo temporal**.

### Recursos
6. **Pico de memória GPU**: máximo de valores amostrados via **NVIDIA Management Library (NVML)**.
7. **Redução de memória**: `1 - M_peak,p/M_peak,FP64`.
8. **Utilização da GPU**: percentual informado via NVML no seu intervalo de amostragem.

### Acurácia
9. **Erro L2 relativo**: `||x_p − x_ref||₂ / ||x_ref||₂`.
10. **Distância ULP**: distância de representáveis no formato p entre saída em p e referência FP64 arredondada para p. Definição detalhada, sinais e agregação ainda precisam ser aprovados.
11. **Erro máximo absoluto**: `max_i |x_p,i − x_ref,i|`.
12. **Evolução temporal do erro**: erro L2 relativo calculado por timestep ou checkpoints compatíveis.

As fórmulas, unidades, limitações e verificações operacionais ficam em [`05-metricas-e-validacao.md`](05-metricas-e-validacao.md). **Nenhum resultado dessas métricas foi medido apenas pela elaboração desta proposta.**

## 7. Reprodutibilidade/controle — slide 12
A proposta menciona:
- Dependências gerenciadas por **Nix**, ambiente de execução versionado e configurações de software constantes;
- CPU governor `performance`, frequências CPU/GPU controladas e registradas, afinidade CPU estável, warm-up;
- Registrar driver NVIDIA, versão CUDA, kernel Linux, commit da aplicação, GPU, hostname e parâmetros.

Esses são compromissos metodológicos da Etapa 1, **não comprovação de que já foram aplicados**. Fixação de clocks e governor depende de acesso/permissões e é registrada mesmo quando impossível. Não modificar cluster compartilhado sem autorização.

## 8. Tratamento estatístico — slide 13
**[ETAPA 1]** 20 execuções declaradas independentes por configuração; identificar pontos fora dos limites de Tukey `Q1−1,5×IQR` e `Q3+1,5×IQR`; IC de 95% com t de Student.

**[PROPOSTA] Salvaguardas metodológicas:**
- Medições só são tratadas como independentes após examinar ordens, aquecimento, cargas concorrentes e pseudorreplicação.
- IQR é **detector**, não regra de descarte automático. Preservar todas as observações e justificar exclusões.
- Planejar réplica inicial pequena apenas para testar método; não substituir 20 sem decisão documentada.
- Preferir análises comparativas da diferença ou razão de tempos com desenho coerente; relatar pressupostos.

## 9. Hipóteses candidatas [PROPOSTA — NÃO APRESENTADAS COMO FATO NOS SLIDES]
- H1: precisão pode afetar tempo de kernels, de cópia e tempo total de modo distinto.
- H2: a economia de armazenamento não equivale necessariamente à redução do pico de memória NVML.
- H3: erro/estabilidade dependem da estratégia de precisão e do número de timesteps.
- H4: precisão × GPU, precisão × aplicação e precisão × workload podem interagir; dados deverão verificar.
- H5: algumas combinações podem falhar, produzir valores não finitos ou ficar indisponíveis, o que também deve ser relatado.

## 10. Decisões ainda abertas [PENDENTE]
1. Commit exato das duas bases, escolha da implementação CUDA e licenças;
2. Como implementar referência FP64 (nativa quando possível; emulação não equivalente em custo);
3. Política de dimensões, timesteps, entradas, modelos físicos, blocos e threads;
4. Definição de amostra para MSamples/s; cronômetro total e time windows;
5. Estratégias específicas FP16/BF16/FP8/FP4 e matriz de compatibilidade;
6. Validação numérica e física, tolerâncias justificadas, ULP e checkpoints;
7. Máquina disponível, controle de clocks/power, isolamento, acesso e limites;
8. Plano experimental completo e análise estatística antes de dados reais.

Registrar soluções justificadas em [`06-decisoes-e-pendencias.md`](06-decisoes-e-pendencias.md).
