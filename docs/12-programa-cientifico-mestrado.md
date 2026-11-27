# Programa científico do mestrado

**[APROVADO]** Direcionamento deliberado por Pedro Rigon em 27/11/2026. O registro trata do
programa da dissertação. As fontes da disciplina, o plano vigente do Paper 1, os critérios de
adequação e os pré-registros têm seus papéis próprios. [Decisões vigentes](06-decisoes-e-pendencias.md) ·
[Plano do Paper 1](11-plano-execucao-pesquisa.md) · [Etapa 1 da disciplina](02-proposta-cientifica.md)

## Problema e objetivos

**Architecture-Aware Precision Optimization for Explicit Stencil Computations on GPUs**

O desempenho e a fidelidade de um estêncil explícito dependem de onde a precisão muda e de
como a GPU executa as conversões, operações e acessos à memória correspondentes. O problema é
decidir quais representações e caminhos de execução oferecem o menor custo para o operador, o
horizonte físico e a tolerância especificados. O custo primário é o tempo total até uma solução
admissível. Capacidade e tráfego de memória, uso das unidades de execução e, quando a medição
for validada, energia completam a avaliação.

> Como explorar as características numéricas, algorítmicas e microarquiteturais das GPUs para
> desenvolver e selecionar políticas de precisão que minimizem o custo computacional de
> aplicações científicas baseadas em estênceis explícitos, respeitando requisitos verificáveis
> de fidelidade numérica?

1. Explicar como faixa, significando, colocação e modo de arredondamento alteram a adequação.
2. Medir como armazenamento, aritmética e organização do kernel deslocam o recurso limitante.
3. Desenvolver e avaliar uma técnica CUDA com benefício e domínio demonstrados diante de
   baselines competitivos sob a mesma exigência de fidelidade.
4. Investigar quanto custa prever e selecionar uma política admissível, verificar a decisão
   prospectivamente e delimitar o que se transfere entre cargas, operadores e GPUs.

**[APROVADO]** A pesquisa tem identidade em HPC, CUDA, aritmética e arquitetura de GPUs. A
análise numérica fundamenta o desenho e a validação computacional. Fletcher e HotSpot3D são os
casos centrais. Os alvos são RTX 4090, L40S, A100 e H200, sujeitos a acesso, aceite de campo e
validação dos caminhos executados. As duas primeiras são produtos da família Ada. Um operador
externo enxuto é **[CONDICIONAL]**, justificado pela hipótese específica que possa desafiar.

## Artigos e integração

### Paper 1 — *A Systematic Characterization of Reduced, Mixed, and Emulated Precision for Scientific Stencil Computations on GPUs*

**[APROVADO]** O primeiro artigo caracteriza globalmente políticas reduzidas, mistas e emuladas.
Seu foco é explicar fronteiras de adequação e custo por mecanismos. A triagem cobre famílias
de estratégias, seguida de contrastes controlados, investigações de mecanismo, confirmação,
diagnóstico arquitetural e testes focalizados de generalização.

As políticas distinguem formatos de entrada, estado, coeficientes, armazenamento, operandos,
cálculo e acumulação, bem como escala, backend, local e modo de quantização. O escopo inclui
formatos nativos e ExMy, ponto fixo, representações compactas e escaladas, compensação e resíduos,
palavra dupla, expansões inteiras, métodos Ozaki e caminhos matriciais corrigidos. A emulação
numérica documenta a semântica de precisão. Evidência de economia física requer medir o
contêiner, o layout e o tráfego efetivos. Q1–Q4, H1–H7, A1/A2, B1–B5, C1–C5, E1–E9 e R0–R8
continuam rastreados no plano do artigo. [Plano do Paper 1](11-plano-execucao-pesquisa.md) ·
[Catálogo de estratégias](10-catalogo-de-estrategias.md)

**[HIPÓTESES DE TRABALHO]** Faixa e colocação podem alterar o mecanismo de erro dominante.
Compactação e emulação podem mudar o recurso limitante. A melhor política admissível pode
mudar entre operadores, cargas ou dispositivos. Cada contraste deve permitir sustentar,
refutar ou delimitar a hipótese. Os resultados da caracterização orientam os trabalhos seguintes.

### Paper 2 — Técnica computacional orientada à arquitetura

**[APROVADO]** Desenvolver uma contribuição CUDA independente a partir de uma oportunidade
explicada no Paper 1. As direções abaixo são **[CANDIDATAS]** e concorrem por um único artigo.

| Direção | Hipótese e evidência para priorização |
|---|---|
| **P2-A — *Decoupling State Quantization from Temporal Blocking in CUDA Stencils*** | Separar a cadência lógica de quantização da profundidade de fusão temporal pode ampliar a fronteira tempo–fidelidade. Evidenciar semântica consistente do estado e dos halos e comparar com compactação e fusão ajustadas. Cobrar conversões, redundância e pressão de registradores. |
| **P2-B — Representações por componente e arquitetura** | Campos, pesos e parâmetros têm papéis numéricos e padrões de acesso distintos. Demonstrar que uma representação ou organização preserva uma propriedade do operador e reduz um custo dominante medido, incluindo empacotamento, escala, vetorização ou reutilização quando pertinentes. |
| **P2-C — Emulação eficiente** | Explorar faixa, estrutura de coeficientes, reconstrução seletiva, compensação ou reutilização de fatias pode deslocar a fronteira de alta fidelidade. Comparar a classe de adequação e o custo total com FP64, palavra dupla e caminhos inteiros ou matriciais concorrentes. |

A escolha depende de um mecanismo isolado, uma hipótese que possa falhar, uma diferença
técnica diante da literatura e um baseline capaz de desafiar a proposta. Uma combinação ou
outra direção cabe se responder melhor a uma pergunta única e respeitar a viabilidade do mestrado.

### Paper 3 — *Predicting Feasible Precision Policies for GPU Stencils under a Limited Evaluation Budget*

**[APROVADO]** Investigar um modelo arquitetural de custo e um modelo de elegibilidade
numérica interpretáveis. A hipótese é que informações disponíveis antes da escolha, calibração
de baixo custo e sondas delimitadas permitam encontrar uma política competitiva gastando menos
que a busca de referência. A avaliação inclui transferência, risco de falso aceite, cobertura,
abstenção, custo total de decisão e verificação final no horizonte de interesse. Comparar com
autotuners e estratégias de busca sob o mesmo orçamento.

Planejar os atributos e casos retidos durante o Paper 1. Distinguir entrada disponível,
calibração paga e diagnóstico posterior. Reter grupos para avaliação fora do ajuste e reservar
condições genuinamente novas para teste prospectivo. Um dispositivo já estudado no Paper 1 pode
ser retido do ajuste. Isso testa uma forma de transferência e deve ser relatado como tal.
O catálogo e os controles do Paper 1 dão ao Paper 3 uma base independente do resultado do Paper 2.

### Dissertação — seleção prospectivamente verificada

**[APROVADO]** Começar com seleção estática. Formular a decisão para uma condição retida,
escolher sob um orçamento e verificar depois a fidelidade e o custo da implementação resultante.
Medir o valor e o custo de reutilizar calibração entre aplicações ou execuções comparáveis.
O resultado científico da integração é a eficácia da decisão prospectiva.

**[CONDICIONAL]** Investigar adaptação durante a execução se houver mudanças temporais que
favoreçam políticas distintas e um sinal útil antes de exceder a tolerância. Comparar com a
melhor política estática admissível, cobrando monitoramento, conversão, checkpoint e recuperação.
Um artigo próprio depende de benefício líquido e contribuição metodológica independentes.

## Roadmap global e critérios de decisão

| Marco | Dependência e critério |
|---|---|
| **Caracterizar e compreender** | Primeiro objetivo operacional. Consolidar referências, baselines, instrumentos e os contrastes do Paper 1. Preservar achados adversos e casos sem diagnóstico conclusivo. O plano detalhado revisado depende de deliberação própria. |
| **Desenvolver e otimizar** | Escolher o ramo do Paper 2 quando uma intervenção explicável competir com baselines fortes e preservar o contrato. Redimensionar se o custo de desenvolvimento, a falta de efeito ou os precedentes enfraquecerem a contribuição. |
| **Modelar e prever** | Preparar conceitualmente durante o Paper 1. Decidir a extensão a partir da disponibilidade de condições independentes, dos limites dos atributos e da comparação sob orçamento comum. |
| **Selecionar e aplicar** | Integrar a evidência num teste prospectivo. Considerar adaptação só após verificar mudança de regime, observabilidade, fidelidade e custo de recuperação. |

O escopo mínimo para a dissertação é a caracterização explicativa, uma investigação
independente delimitada e uma síntese verificável. O escopo recomendado inclui uma contribuição
computacional ou preditiva com validação independente, além de evidência complementar da outra
direção. Três manuscritos independentes constituem a ambição científica. O PEP situa a defesa em
fevereiro de 2028. A aceitação editorial segue seu próprio calendário.

**[PENDENTE]** Aceite dos dispositivos e dos instrumentos, disponibilidade de amostras
independentes, adequação espacial em cargas físicas, escolha da direção P2, transferência
prospectiva de P3 e mérito da adaptação. Os riscos prioritários são efeitos confundidos por
versão ou organização CUDA, referências incompatíveis, escassez de alocações e sobreposição
entre artigos. A mitigação usa contrastes controlados, orçamento estimado por piloto, evidência
de campo por dispositivo, pré-registros e análise em R e Quarto verificada antes da coleta.
[Validação de campo](../validations/field-acceptance.md) · [Diário científico](../lab-notebook/README.md)

## Relação com o PEP

O PEP de março de 2026 (*Computação em Precisão Mista e Emulação de Precisão em Arquiteturas
de GPUs Modernas para Aplicações Científicas e de Alto Desempenho*, §§ 1.2 e 3, orientação de
Philippe O. A. Navaux) mantém correspondência com a revisão de precisão mista e emulação, a
caracterização de GPUs e unidades matriciais e a identificação experimental de compromissos
entre custo e fidelidade. A seleção de políticas concretiza a motivação de orientar o uso dos
formatos segundo a aplicação e a arquitetura.

**[PENDENTE]** Discutir formalmente com o orientador a especialização do objetivo de
decomposição e refinamento iterativo para álgebra linear. Uma formulação correspondente ao
estudo é avaliar decomposição aritmética, compensação e posicionamento da precisão na
propagação temporal de estênceis explícitos. Tratar comparações multivendor como possibilidade
de extensão do PEP, com o recorte experimental aprovado em NVIDIA. O identificador correto
do artigo de Abdelfattah et al. é `2506.11277`. O identificador `2501.07688` indicado no PEP
leva a um artigo de outro tema. A correção e eventual atualização do PEP passam pela orientação.
[Identificador indicado no PEP](https://arxiv.org/abs/2501.07688) ·
[Preprint correto](https://arxiv.org/abs/2506.11277) ·
[Artigo publicado](https://doi.org/10.1137/25M1768539)

O preprint de *Ozaki Scheme II* citado no PEP já tem versão de periódico. [Ozaki et al., IJHPCA](https://doi.org/10.1177/10943420261467787)

## Referências que orientam as comparações

- **Paper 1.** Croci e Giles fundamentam estagnação e arredondamento estocástico no calor.
  Gao e Harms tratam da organização aritmética em ondas. Gu et al. quantificam redundância e
  mudança de gargalo em estênceis com Tensor Cores. Mazumder et al. usam refinamento e SNR para
  orientar redução de precisão. [Croci e Giles](https://doi.org/10.1093/imanum/drac012) ·
  [Gao e Harms](https://doi.org/10.1190/geo2024-0266.1) ·
  [Gu et al., SC26](https://sc26.supercomputing.org/proceedings/papers/paper_pages/pap425.html) ·
  [Mazumder et al., versão pública](https://arxiv.org/html/2610.09089)
- **Paper 2.** FitFloat, EBISU, Plasticine e ZFP fornecem controles para armazenamento e
  fusão. OzakiStencil e o trabalho em WENO-Z são concorrentes diretos para a emulação.
  [FitFloat, SC26](https://sc26.supercomputing.org/proceedings/papers/paper_pages/pap545.html) ·
  [EBISU](https://doi.org/10.1145/3577193.3593716) · [Plasticine](https://doi.org/10.1145/3721145.3725768) ·
  [Fox et al.](https://doi.org/10.1137/19M126904X) · [Arrays ZFP](https://doi.org/10.1177/10943420241284023) ·
  [OzakiStencil, capítulo de tese](https://lucris.lub.lu.se/ws/portalfiles/portal/265116889/thesis-electronic.pdf#page=125) ·
  [WENO-Z, preprint](https://arxiv.org/html/2611.09651)
- **Paper 3 e integração.** Heldens e van Werkhoven oferecem um concorrente de autotuning com
  restrição numérica. PrecTuner combina geração e ajuste em código afim. ADAPT é um antecedente
  de ajuste dinâmico. [Heldens e van Werkhoven](https://doi.org/10.1109/TPDS.2026.3659324) ·
  [PrecTuner](https://doi.org/10.1145/3627535.3638484) · [ADAPT](https://doi.org/10.1109/SC.2018.00051)
