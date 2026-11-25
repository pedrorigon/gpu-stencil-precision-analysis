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
e um acervo de resultados positivos e negativos. O modelo preditivo de custo e erro,
a seleção adaptativa de precisão e o estudo aprofundado da dinâmica do erro são trabalhos
posteriores da dissertação. A campanha completa do artigo prevê A100, RTX 4090, L40S e H200.
P100 e V100 saíram do escopo aprovado.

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

Para resultados finais, exigir cobertura dos tratamentos ou falha final documentada,
estabilidade de controles, integridade de hashes, fidelidade avaliada e regeneração
programática das tabelas e figuras. Os critérios quantitativos da DEC-041 para a campanha
histórica estão no [plano de análise pré-registrado](09-plano-de-analise.md).

## Hardware e operação

Tupi e Grace são os alvos PCAD do desenho inicial. Qualquer extensão a A100 ou H200 depende de seleção explícita, validação dos controles e comprovação do caminho de execução de cada estratégia. Sem replicação de nós, comparações entre GPUs são estudos de caso. A integração concentra a orquestração e a recuperação no ReproHPC.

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

## Sequência de trabalho

| Fase | Aceite |
|---|---|
| R0 | Base integrada e versões fixadas |
| R1 | Séries FP64 e adequação por campo, com casos indeterminados documentados |
| R2 | Catálogo e desenho verificados no smoke |
| R3 | Candidatos e controles validados contra referência e fronteiras |
| R4 | Matriz de compatibilidade e verificações em cada novo hardware |
| R5 | Piloto elegível para escolher alocações e blocos da coleta confirmatória |
| R6 e R7 | Evidência de acurácia, desempenho, recursos e mecanismos nas investigações que forem registradas |
| R8 | Tabelas e figuras regeneradas e revisão científica reunida no diário para artigo e dissertação |

A sequência imediata é o [aceite de campo](../validations/field-acceptance.md), o [piloto R5](../lab-notebook/precision-replication-pilot/index.qmd) e o [estudo confirmatório](../lab-notebook/precision-tradeoff/index.qmd).
