# Plano de execução da pesquisa

## Escopo e autoridade

- **[OFICIAL]** A disciplina exige ambiente detalhado, desenho gerado por código, análise
  reproduzível em programação literária, discussão crítica e validação humana dos resultados.
  O relato da Etapa 3 deve incluir métricas, figuras, limitações e conclusões.
  [Enunciado e rubrica, seções 3 a 5](../docs/references/oficiais/descricao-trabalho.pdf)
- **[ETAPA 1]** Estudar, em GPUs NVIDIA reais, o custo e a fidelidade de alternativas de precisão
  em estênceis 3D. Fletcher simula propagação de ondas TTI com diferenças finitas de oitava ordem
  e leapfrog em dois campos, `p` e `q`. HotSpot3D usa o modelo térmico do Rodinia, vizinhança de sete
  pontos e Euler explícito. FP64 é a referência computacional da discretização.
  [Proposta atualizada, slides 4 a 11](../docs/references/oficiais/etapa-1-atualizada.pdf)
- **[AULA]** Separar controle e coleta da análise posterior, definir a unidade de replicação,
  cruzar os fatores pertinentes, aleatorizar dentro dos blocos e registrar as condições da
  observação. Os procedimentos usados no fatorial em andamento estão versionados.
  [Fundamentação](03-fundamentacao-metodologica.md) · [Plano de análise do fatorial v2](09-plano-de-analise.md)

O **primeiro artigo** é uma caracterização sistemática da precisão reduzida, mista e emulada.
As contribuições são uma decomposição das políticas numéricas por componente, a identificação
dos mecanismos de erro nos dois regimes físicos, a explicação dos custos em diferentes GPUs
e um acervo de resultados positivos e negativos. A campanha completa prevê A100, RTX 4090,
L40S e H200, com aceite por plataforma. P100 e V100 saíram do escopo aprovado.
O [programa científico do mestrado](12-programa-cientifico-mestrado.md) registra o papel do
artigo, as direções concorrentes de otimização, a previsão e a seleção prospectiva.

**[APROVADO · DEC-079 · 27/11/2026]** Executar o plano R0–R8 deste artigo, com E1–E9
em etapas e dois eixos de igual prioridade. E4a investiga adequação e perda de incrementos.
E6a investiga custo, com separação explícita entre L2, DRAM, cálculo e conversões. Preparar
os controles e as análises dos dois eixos em paralelo com R1/R2/R4. Os 18 tratamentos do
estudo integrado e os subconjuntos exploratórios são a primeira evidência sobre uma
caracterização que abrange todas as famílias da matriz abaixo. [Decisão registrada](06-decisoes-e-pendencias.md)

## Perguntas e hipóteses do artigo

As hipóteses de trabalho abaixo serão fixadas com suas cargas, contrastes e observáveis no
pré-registro de cada novo experimento.

| Pergunta | Hipótese de trabalho e contraste |
|---|---|
| **Q1. Que erro domina em cada regime e quando SR ajuda?** | **H1.** No HotSpot3D, a estagnação sob RN está associada ao incremento abaixo de meia distância local entre representáveis do estado. Comparar a fração prevista com as atualizações observadas e medir o viés por semente. Falta de associação com a estagnação ou persistência de viés sob SR contrariam a hipótese. |
| Q1 | **H2.** No Fletcher, o RMS sob SR deve ficar perto de √2 vezes o RMS sob RN quando o erro dominante se propaga como ruído. Comparar RN × SR com a mesma colocação. Melhora sustentada com SR no incremento refuta a extensão da hipótese para a formulação C1. |
| **Q2. Que bits e componentes controlam o erro?** | **H3.** As contribuições de estado e coeficientes podem somar aproximadamente em quadratura. Variar as duas precisões em um fatorial cruzado e estimar a interação. Erro conjunto sistematicamente diferente ou interação relevante contrariam a aproximação. |
| Q2 | **H4.** Uma vez acomodada a faixa do expoente, a redução de um bit de mantissa aproximadamente dobra o erro na faixa de transição. Verificar a inclinação e marcar underflow, saturação, estagnação e pisos de erro. Desvio sistemático com a faixa coberta refuta a lei na carga estudada. |
| **Q3. Onde a mudança de bytes ou unidade reduz o custo?** | **H5.** O ganho do armazenamento reduzido depende do tráfego de DRAM e do custo da conversão. Cruzar carga residente no L2 e carga limitada por DRAM, medir bytes, conversões e vazão relativa ao teto. Ganhos sem associação com esses mecanismos exigem outra explicação. |
| Q3 | **H7.** Com a mesma reestruturação do kernel, a unidade matricial pode ganhar onde a versão escalar é limitada por computação. Comparar `tc32control` e `tc16` com a mesma organização e caracterizar sensibilidade por GPU. Uma razão de tempo sem melhora sob essas condições contraria a hipótese. |
| **Q4. Onde a emulação de alta precisão compete com FP64 nativo?** | **H6.** A previsão é vantagem para palavra dupla e expansão INT8 v5 em Ada e menor custo de FP64 nativo/DMMA onde a vazão nativa é maior (A100/H200). Comparar cada emulação dentro da mesma GPU, condicionada à adequação. Uma emulação adequada que vença o nativo nesse segundo grupo contraria a previsão. |

## Estratégias e prioridades

O [catálogo](10-catalogo-de-estrategias.md) distingue mecanismo de implementação. Para cada contraste, fixar a versão, os formatos dos operandos, coeficientes, cálculo e acumulação. A [documentação dos mecanismos](precision-implementation.md) dá o ponto de partida.

### Matriz de cobertura científica

`F` e `H` indicam Fletcher e HotSpot3D. `RTX` e `L40` são os dois produtos Ada. A e H2
indicam A100 e H200. Os alvos de cada célula dependem de aceite e compatibilidade. Os
nomes em código identificam implementações de partida, versionadas no catálogo. R8 exige
que cada família tenha evidência interpretada ou decisão rastreável de exclusão ou
adiamento. Uma descoberta pode promover uma alternativa, substituir um contraste
redundante ou restringir o domínio de uma conclusão.

| Família e ponto de partida | Mecanismo e teste | Aplicações e alvos de partida | Evidência, estado e prioridade |
|---|---|---|---|
| FP32/FP64, originais e CUDA ajustados | Q1–Q4, E1/E2/E6/E7/E8 | F/H, RTX/L40/A/H2 | Contrato, tolerância, custo por ponto-passo, configuração e orçamento de ajuste. Original preservado. Aceite e ajuste antecipados em R2/R4. **Evidência (X6, edição `b3f0d850…`, RTX 4090 e L40S sob o orçamento de potência; revisão científica pendente):** FP64 contra FP32 de 8,0 a 10,8 no Fletcher e de 2,37 a 7,70 no HotSpot3D. O FP32 atende à DEC-046 no Fletcher (3,0–6,9 × 10⁻⁵) e não no HotSpot3D (0,026 K na 512², 0,096 K na 1024²), onde só o FP64 atende. G2 pela DEC-092. |
| FP16/BF16 e cálculo/acumulação mista, `fp16`, `bf16`, `fp16s`, `bf16s`, `fp16a32` e caminhos Fletcher | Q2/H3, Q3/H5, E1/E3/E6/E7 | F/H, RTX/L40/A/H2 | Comparar estado compacto com cálculo/acumulação largos e reduzir um componente por vez. Aritmética e domínios dependem da implementação. **Evidência (X6, `b3f0d850…`; revisão pendente):** no Fletcher, BF16 em 0,705–0,766 do tempo do FP32, fora da DEC-046 (0,27–0,30); no HotSpot3D, estados de 16 bits em 0,80–0,93 do FP32 na 512² e 0,20–0,58 na 1024², fora (88–1.000 K). A interação com o tamanho da malha (P9-H3) se confirmou nas 12 combinações. |
| FP8 e outros formatos reduzidos, `fp8e4m3s`, E5M2, `emue4m3`, `emufp4`, `emufp6` | Q2/H4, Q3/H5, E1/E3/E6 | F/H, RTX/A primeiro | Alcance, subnormais, saturação e largura física. Semântica lógica e tráfego são critérios independentes. Confirmar instrução executada antes de atribuir ganho a FP8 nativo. **Evidência (X6, `b3f0d850…`; revisão pendente):** E4M3 no estado do Fletcher em 0,848–0,935 do FP32, fora da DEC-046 (10,7); no HotSpot3D, fora com os demais estados reduzidos. V20 (`c56433b2…`, exploratória): o estado do HotSpot3D com RN estagna em todos os formatos de 4 a 16 bits. |
| ExMy e varreduras E/M, A1 | Q2/H4, E3b | F/H, primeiro alvo aceito | Usar oráculo e grade com E e M variando independentemente. Estender em torno das transições. Custo de variantes compactas avaliado à parte. **Evidência:** a V20 (`c56433b2…`, exploratória) localizou as transições: estado do Fletcher entre E8M8 e E8M9, incremento do HotSpot3D com SR entre E5M3 e E5M4 e com RN entre E5M8 e E5M9. No X1 (`83c9ae2a…`, confirmatório nas cargas retidas; revisão pendente), a H4 se confirmou no estado do Fletcher com RN (inclinação −1,004) e no estado e no incremento do HotSpot3D com SR (−0,980 e −0,988), e ficou inconclusiva no incremento com RN. |
| Estado, pesos, incrementos e entradas, C1/C2/C4 | Q1/H1/H2, Q2/H3, E3a/E4/E5 | F/H, primeiro alvo, depois condição retida | Campos e interação, resposta a constantes, passo, fase, incremento e acumulador. C1 depende de equivalência da formulação. **Evidência:** C2: no X1 (`83c9ae2a…`; revisão pendente), a H3 se confirmou, com estado e coeficientes somando em quadratura (mediana de log₂ da razão −0,003; nenhuma das 25 células fora de 2^±0,25), e os coeficientes atendem a partir de M = 7 ou 8. C1: leapfrog incremental validado (`5c38f6d`; CTest `843586`, FP64 a 6,4 × 10⁻¹⁶ do original). C4: incremento e escrita como posições da V21 e do X2 (DEC-095). |
| Ponto fixo e aritmética inteira, `i16q12`, `i32q24`, DP4A | Q2/H4, Q4/H6, E1/E3/E8 | F/H, RTX/A primeiro | Registrar escala, overflow, arredondamento e ISA. Incluir representantes por mecanismo e avaliar redundância de variantes. |
| Escala e compactação, `fp8e4m3s`, escala matricial e A2 | Q2/H4, Q3/H5, E3/E6/E8 | F/H, RTX/A, validar L40/H2 | Bits físicos, metadados, recodificação e blocos parciais. A2 separa escala da unidade matricial. |
| Palavra dupla, `dw32`, B1 | Q4/H6, E8b | F em RTX/A, estender H, L40/H2 por aceite | Medir alcance, erro, custo dos componentes e efeito de contração. `dw32` existente em F. B1 em H depende de validação. |
| Expansões inteiras e Ozaki, `tci8fp64v5`, CRT, `oz64`, B2 | Q4/H6, E8b | F/H, RTX/A primeiro | Comparar qualidade equivalente, domínio e custo de fatias, reconstrução e epílogo. v5 no Fletcher tem evidência histórica local. |
| Correção TF32/FP16/BF16 e caminhos CUDA/MMA/DMMA, `tc32control`, `tc16v8`, `tc16faces`, `tcbf16x9`, B3/B4 | Q3/H7, Q4/H6, E6/E8 | F/H, RTX/A/H2 conforme ISA, L40 para contraste Ada | O halo por faces do HotSpot passou em três malhas no passo `841694.16`. A ablação na RTX 4090 observou mais tráfego em L2 e tempo maior. Preservar a variante para o contraste de coalescência e manter `tc16` como padrão. [Auditoria e baselines](precision-implementation.md#auditoria-de-tensorização-do-paper-1) |
| RN, SR e colocação, `fp16d`/`fp16dsr`, `bf16d`/`bf16dsr`, C4/C5 | Q1/H1/H2, E4/E5 | H e depois F, primeiro alvo e réplica retida | Par com mesma aritmética, incremento pré-soma, atualização escrita, viés por seed e custo de sorteio. Dithering condicionado a um viés observado. **Evidência:** a V08 (`060201d6…`) mostrou que a perda acontece na escrita, com RN perdendo cerca de 100% dos incrementos abaixo de meia distância. No X1, com SR, o erro cai um fator 2 por bit (−0,98 e −0,99). A V21 (DEC-095) mede, por posição, as perdas contra \|δ\|/gap, o viés e a razão SR/RN. |
| Compensação e resíduo, `fp16res`, B5/C3 | Q1/H1, Q2/H3, E4/E5/E8 | H e F quando justificado, primeiro alvo | Verificar se preservar a atualização muda adequação e medir custo do estado adicional. Usar como controle de mecanismo. |
| Fusão, cadência e variantes híbridas, `fp32dt2`, `fp32dt4` e caminhos já implementados | Q3/H5/H7, E6/E8 | H e controles F, RTX/A primeiro | Medir halo, conversões, pressão de registradores e trabalho útil. Ablação para o Paper 1. Novas técnicas do Paper 2 dependem dessa evidência. |
| ZFP, posits/takums e adaptação | Quadro comparativo da literatura | Agenda posterior | Adiados pela dependência de novos contratos e pelo custo de implementação. Rever se uma descoberta demonstrar relevância para uma hipótese do primeiro artigo. |

Atualizar a última coluna com o identificador da análise, domínio e decisão quando uma
família avançar. O [diário](../lab-notebook/index.qmd) liga a pergunta, hipótese, contraste,
evidência, análise, descoberta, decisão, teste seguinte e contribuição. A interpretação
versionada do próprio experimento sustenta mudanças de estado.

### Estratégias a implementar em R3

| ID | Experimento de implementação | Foco da validação |
|---|---|---|
| **A1** | Estender a varredura E/M na transição. No Fletcher, cobrir de 10 a 23 bits de mantissa e contrastes como E5M10, E6M9, E8M7, E8M10 e E8M15. No HotSpot3D, investigar a transição de 4 a 16 bits com SR. | Oráculo de conversão contra RN/SR, alcance, subnormais e saturação. Desempenho para caminhos de armazenamento implementados, com custo de empacotar 24 bits explícito. |
| **A2** | Escala por bloco ou plano no caminho CUDA escalar, com `block_scaled_field.hpp` como ponto de partida. | Isolar o efeito da escala do efeito de Tensor Core. Verificar blocos parciais, cantos, troca de escala, custo de redução e estado fora de faixa. |
| **B1** | Palavra dupla em FP32 no HotSpot3D, reaproveitando a aritmética do Fletcher e expondo a política de contração. | Separar representação, cálculo, entrada e coeficientes. Verificar o erro contra FP64, regressão das referências e custo na mesma GPU. |
| **C1** | Forma de incremento do leapfrog. Representar separadamente o incremento de meio passo, preservando a discretização de ondas pretendida. | Demonstrar, para `p` e `q`, equivalência em aritmética exata, inicialização dos níveis de tempo, escalas, fonte, halo e camada absorvente. Comparar contra o FP64 original ao longo do tempo, inclusive nas fronteiras, antes das comparações de precisão. |
| **C2** | Variar os bits dos coeficientes no Fletcher, da família E8M3 a E8M23, e testar FP16 com adimensionalização. | Cruzar precisão do modelo com a do estado, medir interação, atestar domínio representável dos coeficientes e erro de fase. |
| **C4** | Colocar SR separadamente no incremento, na acumulação ou na escrita onde há quantização, após C1 no Fletcher. | Condições e sementes controladas, alvo de quantização registrado, viés e variância por semente, custo do sorteio e contraste com RN. |

B2 (expansão INT8 v5 nas duas aplicações), B3 (TF32/FP16 com correção para classe FP32),
B4 (DMMA em FP64), B5 (soma compensada no operador), C3 (estado residual ou Kahan) e C5
(dithering determinístico) são extensões propostas, a priorizar pelo piloto e pelo mecanismo.
ZFP, posits/takums e seleção adaptativa ficam para a agenda posterior. Cada candidato entra
na coleta após validar a finalidade numérica, as condições de contorno e os formatos de
operandos e de armazenamento.

## Protocolo numérico e desempenho

### Adequação da DEC-050

1. Medir RMSE e L2 do candidato em relação à referência FP64 no mesmo instante, na mesma
   região e na mesma escala. No Fletcher, excluir halo e camada absorvente, avaliar `p` e
   `q` separadamente e exigir adequação dos dois campos. No HotSpot3D, usar o campo completo
   e reportar erro máximo em K como diagnóstico.
2. Estimar o erro de discretização com séries FP64 no tempo e no espaço, comparando pontos
   coincidentes e mantendo o problema físico. A estimativa temporal usa `dt`, `dt/2` e
   `dt/4`, com o mesmo tempo final. No Fletcher, corrigir a amplitude da fonte da convenção
   histórica por `4^k` no nível temporal `k`. No piloto térmico já preparado, refinar x e y
   por 3 e 9 com quatro camadas fixas e a mesma função inicial suave. Essa estimativa vale
   para o piloto horizontal.
3. Reportar ordem observada, RMSE de cada direção, suporte e alinhamento. Na implementação
   R1, as diferenças devem decrescer acima de 32 ε de FP64 vezes a amplitude RMS e ter
   cosseno de pelo menos 0,95. A correção total usa a norma da soma das correções vetoriais, incluindo o produto interno. Um cancelamento abaixo da resolução ou uma série sem
   convergência deixa a estimativa indeterminada.
4. Comparar κ, a razão entre o RMSE de precisão e o RMSE de discretização, com 0,1.
   Parear carga, região, instante, contrato numérico e SHA-256 de cada referência.
   Valores não finitos no candidato com referência finita reprovam. Com referência
   incompatível, campo ausente ou ausência de estimativa espacial, registrar a lacuna.
   O critério confirmatório do estudo segue a DEC-046. O parâmetro `PRECISION`
   do Rodinia determina o passo do modelo.
5. No Fletcher, medir sismogramas, tempo de chegada, amplitude, dispersão e deriva da
   energia discreta quando os observáveis existirem. No HotSpot3D, acompanhar estagnação,
   balanço térmico, ponto quente e deriva do estado estacionário. Para SR, decompor média
   assinada, viés e variância entre sementes e examinar o espectro do erro.

A equivalência física dos níveis espaciais permanece pendente para as cargas do estudo. O piloto térmico horizontal tem condições de entrada correspondentes entre níveis. No Fletcher, o refinamento espacial precisa alinhar a injeção pontual, a absorção e as fronteiras.

### Desenho, comparabilidade e análise

- **Fase 1, controle e coleta.** Identificar aplicação, carga, GPU, estratégia, implementação,
  réplica e semente. Gerar tratamentos e ordem por código. Aleatorizar em blocos por nó,
  registrar sessão e repetir processos independentes. As repetições internas ampliam a
  janela de medição e pertencem à mesma observação. Fixar CUDA Graphs em OFF no fatorial
  aprovado. Separar a coleta de estados, diagnósticos e Nsight das janelas de tempo.
- **Cargas.** Cruzar caso residente no L2 com caso maior que a capacidade de cache, com os
  mesmos tamanhos nas GPUs e memória limitada pela RTX 4090. Usar o chip sintético ou a entrada Rodinia conforme o contraste térmico e o pré-registro.
  Conferir regime por bytes de DRAM e tamanho do conjunto ativo. Guardar parâmetros de
  fonte, meio, contorno e tempo físico, inclusive nos estudos de refinamento.
- **Controles.** Registrar binários, flags, versão CUDA, driver, UUID, clock SM/memória,
  potência, temperatura, afinidade, warmup e processos concorrentes. Fixar uma versão por
  estratégia no braço principal. Verificar hashes de saída determinística por nó e contrato.
  Validar sentinelas e registrar quedas, censura, `domain_unsupported` e
  `resource_unavailable`. Usar a regra de validade da sessão e o protocolo da revisão.
- **Desempenho e recursos.** Separar tempo total, mediana da região de kernels por simulação
  e transferências H2D/D2H. Derivar tempo e energia por ponto-passo, vazão, pico NVML, bytes
  alocados, tráfego de DRAM e banda atingida. Relatar ocupação, instruções por unidade,
  conversão e espera em perfis. Medir os tetos de banda, FP32/FP64, MMA e conversão na mesma
  GPU. Energia como evidência comparativa exige E9.
- **Fase 2, análise.** Verificar os manifests, consolidar sem regravar os brutos, selecionar
  a primeira tentativa válida conforme o plano e avaliar sensibilidade incluindo tentativas
  válidas adicionais. Conservar e investigar atípicos. Estimar contrastes dentro de cada GPU
  com IC que respeita o agrupamento por alocação e réplicas a partir da variância do piloto e multiplicidade conforme plano
  registrado. Reportar valores absolutos, razões contra FP32 e FP64, curvas de erro no tempo
  e Pareto tempo × erro por aplicação e GPU.
- **Escopo estatístico.** Mede-se uma instância de cada modelo na comparação principal.
  Tratar GPU e sessão como fatores e declarar a variação entre nós onde houver mais de uma
  unidade. Comparar a mesma configuração de kernel, código e flags, registrar SASS e
  contagens e separar a ablação de versões. Um contraste entre modelos é estudo de caso
  com mecanismo medido, com inferência limitada ao hardware e às condições amostradas.

### Controles CUDA e adequação

Preparar baselines em R0–R4. Preservar os originais para rastreabilidade. Para inferência
de custo, ajustar os caminhos CUDA FP32/FP64 no mesmo orçamento e guardar launch,
flags, binário, SASS, dispositivo, tempos e critério de seleção. Usar esta hierarquia de
controles quando o contraste exigir:

- Igualdade numérica antes da comparação de organização. Conferir campos, fonte,
  contorno, tempo físico e trabalho útil, com igualdade de bits onde o contrato permitir.
- Armazenamento físico com operandos, cálculo e acumulação comparáveis. Escala, largura
  do contêiner, alinhamento, metadados e número de conversões entram no custo.
- Cálculo e acumulação com o mesmo estado e coeficientes. Registrar aritmética e FMA
  efetivos. Para MMA, controlar layout, operandos e trabalho redundante no escalar.
- Conversão e reconstrução medidas em diagnósticos separados e no custo total. Para medir
  cache, registrar replay, priming e clock do perfil. Verificar tráfego e tetos medidos.

DEC-046 continua o critério confirmatório de E7a. A DEC-050 estima erro de discretização
no suporte em que houver pareamento físico. Registrar erro de preparação dos parâmetros,
erro de implementação e fidelidade à referência FP64 separadamente. Relatar adequação às
grandezas físicas com a justificativa da tolerância. Referência incompatível ou evidência
insuficiente produz classificação indeterminada. Mudanças materiais nesses contratos,
hipóteses ou critérios exigem deliberação antes da coleta confirmatória.

Para resultados finais, exigir cobertura dos tratamentos ou falha final documentada,
estabilidade de controles, integridade de hashes, fidelidade avaliada e regeneração
programática das tabelas e figuras. Os critérios quantitativos da DEC-041 para a campanha
histórica estão no [plano de análise pré-registrado](09-plano-de-analise.md).

## Hardware e operação

Tupi e Grace são os alvos PCAD do desenho inicial. Qualquer extensão a A100 ou H200 depende de seleção explícita, validação dos controles e comprovação do caminho de execução de cada estratégia. Sem replicação de nós, comparações entre GPUs são estudos de caso. Pela DEC-100, validações puramente numéricas podem rodar no `chuc` (A100, Grid'5000) quando o PCAD estiver congestionado ou inacessível, com a plataforma declarada e os resultados separados. A integração concentra a orquestração e a recuperação no ReproHPC.

## Desenvolvimento, validação e experimentação (DEC-080)

**[APROVADO · 27/11/2026]** O trabalho do Paper 1 passa por três fases distintas.

- **Desenvolvimento.** Implementar estratégias, otimizar kernels, aprimorar aplicações e ferramentas e corrigir problemas. A evidência são o código e os testes.
- **Validação.** Verificar se uma implementação, ferramenta, protocolo ou ambiente serve ao propósito, com critério de aceitação declarado antes da coleta. Inclui corretude numérica e funcional, desempenho preliminar, diagnóstico arquitetural, controles experimentais, instrumentação e preparação metodológica. As medições são diagnósticas: podem motivar hipóteses, nunca as confirmam. Dados, análises e resultados ficam em [validations/](../validations/index.qmd).
- **Experimentação científica.** Responder a uma pergunta registrada do Paper 1 com implementações validadas, baselines competitivos e ambiente qualificado, seguindo desenho, métricas e critérios definidos antes da coleta. Dados e resultados ficam em `experiments/`, `experiments-raw-output/` e `experiments-results/`.

**Critérios de prontidão de um experimento científico.**

| Critério | Exigência |
|---|---|
| G1. Implementação | Contrato numérico registrado. Testes de corretude aprovados na GPU-alvo e na revisão congelada. Caminho ISA conferido em PTX/SASS. Domínio de validade declarado. |
| G2. Competitividade | Baseline nativo ajustado por GPU com orçamento fixo de ajuste. A implementação atinge pelo menos 70% do teto medido do recurso limitante, ou a lacuna é explicada por um mecanismo demonstrado. |
| G3. Ambiente | Experimentos de tempo exigem smoke completo na revisão congelada e a trava pareada verificada sob carga. Experimentos puramente numéricos dispensam a trava e exigem determinismo e os mesmos binários. |
| G4. Referências | FP64 reprodutível por hash, estimativa de discretização nas cargas usadas ou indeterminação declarada, tolerâncias congeladas. |
| G5. Desenho | Pré-registro completo, réplicas dimensionadas por piloto quando o estimando é tempo, pipeline em R e figuras verificados com dados artificiais. |
| G6. Custódia | *Fetch*, atestação em duas cópias e pacote verificados. |
| G7. Aprovação | Confirmatórios e campanhas de custo relevante aprovados pelo responsável. |

**Classificação das atividades.** Os nomes E1–E9 abaixo continuam como linhas de investigação. Cada atividade tem agora uma classe e um código.

| Atividade anterior | Classe | Código |
|---|---|---|
| Smokes de publicação, execução nativa e Grid'5000; aceite de campo | Validação de ambiente e controles | V01–V03, V18 (Grace), V19 (H200) |
| Overhead do controlador e da telemetria | Validação de instrumentação | V04 |
| E2b e E2a | Validação de referência e discretização | V05, V06 |
| E1a | Validação: triagem de adequação para selecionar políticas | V07 |
| E4a | Validação da instrumentação numérica | V08 |
| E6a | Validação do harness de perfil e diagnóstico arquitetural | V09 |
| Auditoria e ablações de Tensor Cores | Validação de qualidade de implementação | V10 |
| Ajuste de baselines | Validação de baselines | V11 |
| Trava de clocks e sondas | Validação de controles | V12 |
| R5 | Validação metodológica: piloto de variância sob a trava pareada | V13 |
| Validação M1 de energia | Validação de instrumento | V14 |
| Corretude por GPU, custódia e HPCAtlas | Validação | V15, V16, V17 |
| Triagem da grade E/M do A1 e do C2 (DEC-093) | Validação | V20 |
| E3, E4/E5, E6, E8 | Experimentos científicos | X1 (E3), X2 (E4/E5), X3 (E6), X4 e X5 (E8) |
| E7a, E7b, E9 | Experimentos científicos | X6 (`precision-tradeoff`), X7, X8 |

**Experimentos científicos do Paper 1.**

| Experimento | Pergunta e hipóteses | Desenho | Pré-requisitos |
|---|---|---|---|
| X1. Fronteiras de adequação | Q2 · H3, H4 | Componente (estado, coeficientes, incremento) × grade E/M nas transições × aplicação × duas cargas âncora e uma retida | V05–V07, A1, C2 e a triagem V20 (DEC-093). Dispensa a trava. |
| X2. Estagnação e colocação | Q1 · H1, H2 | RN/SR × posição (incremento, acumulação, escrita) × operador × horizonte, com sementes dimensionadas por piloto | V08, C1 e C4. Dispensa a trava. |
| X3. Custo da representação | Q3 · H5 | Só armazenamento, com controle de mesma organização, em tamanhos do regime residente em L2 ao limitado por DRAM, nas quatro GPUs | V09, V11, V12 e piloto próprio |
| X4. Unidade matricial | Q3 · H7 | Escalar ajustado vs. MMA no mesmo contrato, com previsão do modelo HORSE registrada antes da medição | V10, V11 e ambiente qualificado |
| X5. Alta fidelidade emulada | Q4 · H6 | `dw32`, INT8/Ozaki, CRT e BF16×9 vs. FP64 ajustado e DMMA, com fidelidade igual | B1, DMMA verificado e ambiente qualificado |
| X6. Estudo integrado | P9-Q1 · P9-H2b, P9-H3 | 18 células, J e K do piloto V13 | V13 e congelamento das implementações |
| X7. Transferência | Previsões de X1–X5 | Condições retidas | X1–X5 |
| X8. Energia | Fronteira de energia | Depende de V14 | V14 |

O dimensionamento do piloto V13 vale para as razões de tempo do X6. X3–X5 precisam de pilotos próprios. O acompanhamento contínuo está em [docs/13](13-acompanhamento-paper1.md).

## Experimentos e critérios de passagem

| Experimento | Protocolo e evidência exigida |
|---|---|
| **E1** Triagem numérica | Medir contra FP64 no desenho integrado e preparar as comparações de discretização. Registrar cobertura por campo e carga. |
| **E2** Discretização | Séries FP64 independentes no tempo e espaço com ordem observada e evidência por campo. Validar a extrapolação e justificar casos indeterminados. |
| **E3** Colocação no Fletcher | Fatorial de estado, modelo, operador e arredondamento. Braço de acurácia com 10 sementes independentes para SR, diagrama de fronteiras e controles para C1. |
| **E4** Colocação no HotSpot3D | Contrastes de incremento, acumulação, estado e compensação, com entrada Rodinia e carga limitada por DRAM. Controlar a faixa de temperatura e a estagnação. |
| **E5** Mecanismos do erro | Evolução de estagnação, viés, variância, espectros e erro em região quiescente. Usar os observáveis físicos e sementes registrados. |
| **E6** Contadores e tetos | Nsight por GPU e kernel com bytes, instruções, ocupação, esperas e limites medidos. Registrar permissão dos contadores e overhead em perfil separado. |
| **E7** Desempenho | Braço principal cruzado nas quatro GPUs, com as implementações fixadas, cargas comuns, controle de sessão e resultados finais válidos ou falhas declaradas. |
| **E8** Ablação | Comparar v1 e candidata nas mesmas cargas e GPUs, com hashes determinísticos e métricas por unidade, formato e versão. |
| **E9** Energia | Validar o contador NVML contra a integral da potência em regime estável, seguindo o M1. Fixar duração mínima confiável e documentar incerteza antes da análise de energia por ponto-passo. |

### Desenhos iniciais e decisões

| Etapa | Contraste programado e critério de passagem |
|---|---|
| **R5** | Preservar 108 ensaios, 18 células × 2 blocos × 3 alocações de uma GPU aceita. Estimar variação de sessão × célula e resíduo, examinar blocos, estabilidade e sensibilidade. Avaliar a meia-largura de 0,5%, o menor efeito de interesse prático e custo em GPU-hora. Fixar J/K e semente da primeira confirmação. Outros estimandos, cargas ou GPUs podem exigir seus próprios pilotos. |
| **E1a/E1b** | Triagem inicial nas cargas `hs3d-512x512x8-s5000` e `fl-tti-c184-a16-t0.5`, com referência FP64, campos completos no fim e trajetórias selecionadas. Rotular alcance, posição, não finitude, inadequação e indeterminação. E1b usa lacunas da matriz para ampliar por mecanismo. |
| **E2a/E2b** | Validar o protocolo temporal dos dois solvers e o piloto térmico horizontal com centros coincidentes. Aplicar em carga física se fonte, contorno, descritores e horizonte forem compatíveis. Reportar piso, ordem observada e alinhamento. |
| **E4a/E4b e E5** | E4a isola incremento pré-soma, atualização pré-escrita e estado escrito em pares RN/SR do HotSpot3D. Reportar perda versus distância direcional, com empates, saturação e domínio separados. E4b separa soma, escrita e representação residual conforme o achado. E5 compara propagação, viés e variância por seed nos dois operadores. |
| **E6a** | No HotSpot3D, usar o controle FP32 no kernel misto para isolar a organização CUDA nos contrastes de armazenamento. Confrontar os regimes L2/DRAM, com tempo fora do profiler. Medir tráfego, conversão, registradores e ocupação, com controle de replay e tetos. Começar ao lado de E4a. Usar Fletcher para custo de coeficientes e escalabilidade ou justificar um controle mais simples de cache. [Pré-registro](../validations/precision-e6a-profile/protocolo.qmd) |
| **E3a/E3b** | Cruzar estado e pesos no Fletcher, com resposta a constantes, fase, ambos os campos e interação vetorial. Varrer E/M na região de transição identificada. Confirmar a direção em outra entrada ou meio e registrar refutação quando o mecanismo não se transferir. |
| **E7a/E7b** | A primeira confirmação usa `precision-tradeoff`, com D8 e análise de sensibilidade do primeiro bloco. A segunda confirma mecanismos em desenho novo, com condições retidas e hipóteses congeladas ao fim da exploração. |
| **E8a/E8b e E9** | Ablações de organização e unidade, e fronteira de emulação vs. FP64 com qualidade igual. E9 depende de M1 para comparar energia. Uma não reprodução aciona diagnóstico de semântica, faixa, clocks ou organização antes de ampliar a campanha. |

### Prontidão e transferência

Para cada coleta, registrar perguntas, trabalhos relacionados, estimandos, falsificadores,
desenho, validações, critérios, análise e recuperação em `lab-notebook/`. Implementar as
figuras e tabelas em R antes da coleta e verificar o pipeline com fixtures identificadas
em edição separada. Fechar cobertura e integridade, estimar efeitos, investigar explicações
alternativas e registrar a decisão antes de avançar para um experimento dependente. Tratar
descoberta exploratória e confirmação independente em edições e coletas distintas.

Preservar atributos disponíveis antes da decisão, custo de calibradores e atributos
retrospectivos em campos identificáveis. Reter cargas, condições de entrada, horizontes ou
configurações para teste posterior. Um dispositivo estudado neste artigo pode ser retido
do ajuste, e a interpretação desse teste deve declarar o conhecimento prévio. Os ramos do
Paper 2 e a modelagem do Paper 3 recebem os artefatos, sem implementação antecipada.

## Sequência de trabalho

| Fase | Aceite |
|---|---|
| R0 | Base integrada, versões fixadas, cobertura rastreável e baselines designados |
| R1 | Séries FP64 e adequação por campo, com casos indeterminados documentados |
| R2 | Catálogo e desenho verificados no smoke |
| R3 | Candidatos e controles validados contra referência e fronteiras |
| R4 | Matriz de compatibilidade e verificações em cada novo hardware |
| R5 | Piloto elegível para escolher alocações e blocos da primeira coleta confirmatória |
| R6 e R7 | Evidência de adequação e custo, ablação explicativa, resultados adversos e pelo menos um teste independente com domínio declarado |
| R8 | Matriz de cobertura reconciliada, tabelas e figuras regeneradas, artefato verificável e artigo revisado |

As primeiras dependências de campo são o [aceite PCAD](../validations/field-acceptance.md)
e o [aceite A100](grid5000-operational-and-experimental-guide.md). Preparar E1a, E2,
E4a e E6a em paralelo. O [piloto R5](../validations/precision-replication-pilot/index.qmd)
precede o [estudo confirmatório](../lab-notebook/precision-tradeoff/index.qmd). O R5 é a
primeira coleta metodológica. E1a inicia a triagem, e E4a e E6a iniciam as frentes de
mecanismo. Estimar o custo de alocação após o smoke e o piloto, incluindo preparo,
referências, margens, checkpoints e perfis. O teto de campanha e as alterações materiais
do protocolo passam por deliberação antes da coleta correspondente.
