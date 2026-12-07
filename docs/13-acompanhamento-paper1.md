# 13 — Acompanhamento do Paper 1

Fonte única do estado do Paper 1 (DEC-080). O [plano](11-plano-execucao-pesquisa.md) define fases, validações V e experimentos X. As [decisões e o registro de evidências](06-decisoes-e-pendencias.md) guardam o histórico. Atualizar esta tabela ao concluir etapas, iniciar frentes ou encontrar bloqueios.

Status: **concluído e validado**, **aguardando validação**, **em andamento**, **pendente**, **bloqueado** ou **aguardando aprovação**.

**Situação em 07/12/2026, 18h UTC.**
- **Evidências científicas:** o Paper 1 tem duas, o X6 (edição `b3f0d850…`) e o X1 (edição `83c9ae2a…`). As duas passaram por [revisão independente](revisoes-independentes/README.md) e esperam a sua revisão científica e as decisões sobre os achados.
- **X2:** finalizado (edição `91caf090…`). A H2 confirma nas três posições. A H1 confirma no incremento e fica inconclusiva na escrita, porque a célula E8M13 contraria. A sua revisão está pendente.
- **Secundária de trava fixa do X6:** completa no `tupi2`. No `grace2`, as 3 sessões esperam o nó.
- **V23:** os diagnósticos pedidos pelas revisões rodam na alocação interativa do `tupi1` ([protocolo](../validations/review-diagnostics/protocolo.md)).
- **Grid'5000:** pela DEC-100, validações puramente numéricas podem rodar no `chuc` (A100) quando o PCAD estiver congestionado.
- **Repositórios:** estudo, ReproHPC e HPCAtlas foram enviados ao GitHub em 07/12, só com a `main`, com as tags de registro.
- **Brutos:** os pacotes selados das 5 execuções científicas encerradas (X1, X2, X6 nos dois nós e secundária no `tupi2`) estão no GitHub em Git LFS desde 07/12, num total de 260 MB comprimidos. A secundária do `grace2` entra quando rodar. As validações ficam em duas cópias locais, como manda a política.

## Panorama: o caminho até o Paper 1

Visão resumida de tudo o que o plano prevê até o artigo; o detalhamento por etapa está na tabela mais abaixo. Status: **feito** (concluído e validado), **feito, revisão pendente**, **em andamento** e **pendente**. As datas de entrega da disciplina não estão registradas no repositório.

| # | Fase | Passo | Status | Observação |
|---|---|---|---|---|
| 1 | Planejamento | Proposta (Etapa 1) apresentada | feito | `etapa-1-atualizada.pdf` |
| 2 | Planejamento | Programa, plano R0–R8, governança V/X e critérios G1–G7 | feito | DEC-078 a DEC-080 |
| 3 | R0 Base | Fletcher e HotSpot3D integrados, ambiente Nix e CUDA fixado, baselines originais preservados | feito | — |
| 4 | R0 Base | ReproHPC: alocação, controles de CPU e GPU, trava, orçamento de potência, custódia | feito | DEC-081, DEC-087 |
| 5 | R1 Referências | V05 e V06/V06b: erro de discretização no espaço e no tempo | feito | Ordens 1,0001 / 1,998 / 1,19 (dois termos) |
| 6 | R1 Referências | V07: triagem de adequação nas cargas âncora | feito | DEC-046 |
| 7 | R2 Catálogo | V01, V02 e V18: smokes de publicação e nativos (`tupi`, `grace`) | feito | 18/18 |
| 8 | R3 Estratégias | A1 e C2: formatos (E, M) escolhidos na execução | feito | — |
| 9 | R3 Estratégias | C1: leapfrog incremental | feito | FP64 a 10⁻¹⁵ do original |
| 10 | R3 Estratégias | C4: SR por posição (incremento e escrita) | feito | Acumulação reduzida fica como extensão |
| 11 | R3 Estratégias | Instrumento de perdas por \|δ\|/gap (H1) | feito | — |
| 12 | R3 Estratégias | A2: escala por bloco no caminho escalar | pendente | Habilita parte do X3/X4 |
| 13 | R3 Estratégias | B1: palavra dupla no HotSpot3D | pendente | Pré-requisito do X5 |
| 14 | R3 Estratégias | Extensões B2–B5, C3 e C5 | pendente | A priorizar pelo mecanismo |
| 15 | R4 Hardware | RTX 4090 e L40S: aceite, trava pareada, formas de bloco (V11b, V12) | feito | — |
| 16 | R4 Hardware | A100 (`chuc`): aceite V03 | feito | CTest em SM80 (V15) pendente |
| 17 | R4 Hardware | H200: aceite V19 e CTest em SM90 | pendente | — |
| 18 | Validações | V04 sobrecarga do controlador; V08 sonda de incrementos; V09 harness do Nsight (RTX 4090) | feito | — |
| 19 | Validações | V10: auditoria de Tensor Cores | em andamento | Coalescência e mapeamento |
| 20 | Validações | V13 (R5): piloto de variância e dimensionamento | feito | A revisão do X6 aponta a interação mal estimada |
| 21 | Validações | V14: instrumento de energia | feito | DEC-084 |
| 22 | Validações | V16 e V17: custódia em duas cópias e HPCAtlas | V17 feito; V16 em andamento | Falta a secundária do `grace2` |
| 23 | Validações | V20 e V21: triagens E/M e SR que desenharam o X1 e o X2 | feito | — |
| 24 | Validações | V23: diagnósticos das revisões (`tupi1`) | feito | CPU sem efeito; grafo −7 a −9% na 512²; kernel ≤ 3%; transições do X1 dependem do horizonte |
| 25 | Validações | V22: piloto do X3, com a imagem de perfil ARM64 | pendente | Desenho afetado pelas revisões |
| 26 | R6–R7 Ciência | X6: estudo integrado tempo × energia × adequação | feito, revisão pendente | Secundária do `grace2` na fila |
| 27 | R6–R7 Ciência | X1: fronteiras de bits (H3, H4) | feito, revisão pendente | — |
| 28 | R6–R7 Ciência | X2: viés, estagnação e SR (H1, H2) | feito, revisão pendente | H2 confirma; H1 confirma no incremento, inconclusiva na escrita |
| 29 | R6–R7 Ciência | X3: custo da representação (H5) | pendente | Depois da V22 |
| 30 | R6–R7 Ciência | X4: Tensor Cores (H7) | pendente | Depois da V10 |
| 31 | R6–R7 Ciência | X5: alta precisão emulada contra FP64 (H6) | pendente | Depende do B1 e do DMMA |
| 32 | R6–R7 Ciência | X7: transferência para condições novas | pendente | Depois do X1–X5 |
| 33 | R6–R7 Ciência | X8: fronteira de energia | pendente | — |
| 34 | Decisões | Achados das revisões do X6 e do X1 e enquadramento caracterização × adequação | pendente | Suas |
| 35 | Decisões | Variabilidade entre nós (desenho próprio) e extensão a A100/H200 | pendente | Suas |
| 36 | Custódia | Publicação dos brutos (Git LFS) | feito (5 execuções) | X1, X2, X6 e secundária `tupi2`; a secundária do `grace2` entra quando rodar |
| 37 | R8 Síntese | Matriz de cobertura reconciliada | pendente | — |
| 38 | R8 Síntese | Tabelas e figuras finais regeneradas por código | pendente | — |
| 39 | R8 Síntese | Artefato verificável e reprodução num clone limpo | pendente | — |
| 40 | R8 Síntese | Redação do Paper 1 e revisão humana | pendente | — |
| 41 | Disciplina | Relatório final (Etapa 3, template ACM) e apresentação | pendente | Datas do cronograma da disciplina |

**Quanto falta.**
- **Feito:** a base, as referências, o catálogo, o hardware das duas GPUs Ada e as validações de método. As estratégias de R3 que o X1 e o X2 exigem também estão prontas.
- **Experimentos:** dos oito, três estão analisados (X6, X1 e X2), todos com a sua revisão científica pendente.
- **Falta:**
  - os experimentos de custo e de unidade (X3, X4 e X5) e os seus pré-requisitos (V22, V10, A2, B1, o DMMA e o aceite da H200);
  - o teste de transferência (X7) e a energia (X8);
  - as suas decisões sobre as revisões;
  - toda a síntese do R8.

## Como será o Paper 1

**Título aprovado:** *A Systematic Characterization of Reduced, Mixed, and Emulated Precision for Scientific Stencil Computations on GPUs* ([programa científico](12-programa-cientifico-mestrado.md)).

**Em uma frase.** Um estudo de caracterização, por medição em GPUs NVIDIA reais, de como a precisão reduzida, mista e emulada muda o erro, o tempo, a energia e os recursos em dois estênceis 3D de física diferente. O estudo explica, por mecanismos numéricos e de hardware, onde cada estratégia compensa e onde falha.

### O problema

- **O apelo dos formatos curtos.** GPUs recentes oferecem FP16, BF16, FP8 e Tensor Cores com vazão muito maior que FP32 e FP64. Nas GPUs Ada usadas, a vazão FP64 é 1/64 da FP32.
- **Por que os estênceis são sensíveis.** Simulações por estêncil costumam ser limitadas pela memória e acumulam arredondamento ao longo de milhares de passos. Gravar o estado em menos bits reduz o tráfego, mas pode distorcer ou congelar a solução.
- **A lacuna.** A literatura traz resultados isolados (um formato, uma aplicação, uma GPU) e costuma confundir três pares de coisas: armazenamento com aritmética, formato com implementação, "mais rápido" com "adequado". Falta uma caracterização que separe os componentes da política numérica e explique por mecanismo quando o erro é tolerável e quando o ganho de custo é real.

### O que o artigo estuda

- **Duas aplicações, dois regimes físicos.**
  - Fletcher: onda acústica TTI, estêncil de oitava ordem, leapfrog, campos `p` e `q`, camada absorvente. Regime ondulatório, em que o erro se propaga como ruído e fase.
  - HotSpot3D (Rodinia): difusão térmica, estêncil de 7 pontos, Euler explícito. Regime difusivo, com incrementos pequenos frente ao estado, em que o erro aparece como viés e estagnação.
- **Estratégias, agrupadas em famílias** ([catálogo](10-catalogo-de-estrategias.md)):
  - FP64 e FP32 nativos e ajustados;
  - FP16 e BF16 com cálculo e acumulação variados;
  - FP8 e formatos ExMy emulados, com qualquer expoente e mantissa;
  - RN contra SR, em cada posição: estado, incremento e escrita;
  - reformulações (leapfrog incremental, estado centrado);
  - ponto fixo, escala por bloco, compensação e resíduo;
  - palavra dupla, expansões inteiras e Ozaki;
  - caminhos de Tensor Cores (TF32/FP16 corrigidos, DMMA).
- **GPUs:** RTX 4090 e L40S (Ada) no núcleo; A100 e H200, de FP64 forte, como extensão se aprovada.
- **O que se mede:**
  - erro: L2 relativo, máximo, ULP, viés, evolução no tempo, amplitude e fase;
  - tempo de kernel e ponta a ponta;
  - energia, memória e tráfego (Nsight);
  - clocks e potência.

### Perguntas, hipóteses e estado da evidência

| Pergunta | Hipóteses | Experimentos | Evidência até agora |
|---|---|---|---|
| Q1. Que erro domina em cada regime e quando o SR ajuda? | H1: na difusão, o erro do RN é viés e o SR o remove. H2: nas ondas, o SR dá cerca de √2 do erro do RN | X2 (V08 e V21 como base) | X2 finalizado: H2 confirma nas três posições (log₂ da razão de 0,31 a 0,54); H1 confirma no incremento e fica inconclusiva na escrita, com uma célula abaixo do limiar de 0,9. O SR remove o viés em todas as células |
| Q2. Que bits e componentes controlam o erro? | H3: estado e coeficientes somam em quadratura. H4: cada bit a menos dobra o erro | X1 (V20 como base) | Confirmadas no X1, com ressalvas da revisão: curvatura perto da adequação, orçamento de bits acoplado, dependência da carga e do horizonte |
| Q3. Onde a mudança de bytes ou de unidade reduz o custo? | H5: tráfego de DRAM, residência na L2 e conversões. H7: Tensor Cores | X6, X3, X4 | O X6 mostra a interação com o tamanho. O mecanismo fica para o X3; o X4 está pendente |
| Q4. A emulação de alta precisão compete com o FP64 nativo? | H6 | X5 | Pendente |
| Generalização e energia | Previsões do X1–X5 | X7, X8 | Pendente |

### Contribuições que o leitor leva

1. **Decomposição da política numérica por componente.** Estado, coeficientes, incremento; armazenamento, cálculo, acumulação; arredondamento. Vem com leis verificadas: erro proporcional a 2⁻ᴹ, soma em quadratura e o contraste viés × ruído.
2. **Mecanismos de erro nos dois regimes.** Na difusão, o RN enviesa e o SR corrige. Nas ondas, o SR piora cerca de √2. Mostra também como reformular (centrar, incrementar) muda o resultado sem mudar o formato.
3. **Custo explicado por mecanismo de hardware.** Bytes, L2 ou DRAM, conversões, regime de potência e custo fora do kernel, separando o efeito do formato do efeito da implementação, em GPUs diferentes.
4. **Tensor Cores e emulação de alta precisão contra FP64 nativo**, com fidelidade igual.
5. **Acervo de resultados positivos e negativos e artefato reproduzível.** Pré-registros com hash, brutos com recibos em duas cópias, análises regeneradas por código em R e Quarto.

### Seção por seção

1. **Introdução.** Motivação (formatos curtos em GPUs e estênceis científicos), a lacuna, as quatro perguntas, as contribuições e os principais achados.
2. **Fundamentos e trabalhos relacionados.**
   - Formatos (IEEE, BF16, FP8, ExMy) e RN × SR, com a teoria do SR na equação do calor (Croci & Giles).
   - Precisão reduzida em clima e sísmica (Klöwer et al.; Paxton et al.; Fabien-Ouellet).
   - Álgebra linear mista (Higham & Mary) e ajuste automático de precisão (Precimonious).
   - Avaliação multimétrica de erro em dados científicos (Baker et al.; Z-checker).
   - Metodologia de medição em HPC (Hoefler & Belli; Kalibera & Jones; variabilidade entre GPUs, Sinha et al.).
3. **Aplicações, estratégias e contrato numérico.**
   - Física, discretização, cargas e horizonte das duas aplicações.
   - O que cada estratégia armazena, calcula e acumula, e onde arredonda.
   - A emulação ExMy e as reformulações.
4. **Metodologia experimental.**
   - Plataformas e controles: orçamento de potência, travas de clock, CPU.
   - Métricas de erro e réguas de referência: FP64, erro de discretização (κ), critérios de adequação.
   - Desenho: fatores, blocos, aleatorização e réplicas dimensionadas por piloto.
   - Separação entre validação e confirmação, com pré-registro e cargas retidas.
   - Modelos estatísticos, custódia e reprodutibilidade.
5. **Resultados numéricos.** Erro por bit e por componente (X1). Orçamento conjunto de bits (quadratura). Viés contra ruído e o efeito do SR por posição (X2). Evolução no tempo e mapas espaciais do erro. Transições de adequação e a sua dependência da carga e do horizonte.
6. **Custo e recursos.**
   - Razões de tempo e energia por GPU (X6).
   - Interação com o tamanho e a residência em cache (X6, X3).
   - Atribuição a tráfego e conversões pelo Nsight (X3).
   - Efeito do regime de potência (secundária de trava fixa).
   - Custo ponta a ponta, incluindo a construção do modelo.
7. **Tensor Cores e emulação.** Unidade matricial contra escalar ajustado (X4). Palavra dupla, Ozaki/INT8 e DMMA contra FP64 nativo (X5), na A100 e na H200 se aprovadas.
8. **Compromissos e transferência.** Fronteiras erro × custo contínuas, por aplicação e GPU. Previsões testadas em condições novas (X7). Fronteira de energia (X8).
9. **Discussão.**
   - Quando usar o quê.
   - Resultados negativos.
   - Limitações: um exemplar por GPU, cargas sintéticas, implementações e não formatos, carga 1024² com física diferente.
   - Ameaças à validade.
10. **Conclusão e trabalhos futuros.** Ponte para o Paper 2 (técnica nova) e o Paper 3 (previsão).
11. **Apêndice do artefato.** Como reproduzir e tabelas completas.

### Figuras e tabelas centrais

- Tabela do contrato numérico de cada estratégia.
- Erro em função dos bits de mantissa, por componente e aplicação.
- Mapa do cruzamento estado × coeficientes, com o desvio da quadratura.
- Viés e RMS ao longo da simulação, RN contra SR, por posição.
- Mapas espaciais de erro com escala fixa, em instantes pré-especificados (em decisão).
- Razões de tempo e de energia com IC, por GPU e carga.
- Interação com o tamanho e atribuição de tráfego.
- Fronteiras erro × custo.
- Tensor Cores e emulação contra FP64.

### O que fica fora do Paper 1

- ZFP, posits e takums, e a seleção adaptativa (agenda posterior).
- Técnicas novas de kernel, que vão para o Paper 2, e modelos preditivos, que vão para o Paper 3.
- Outras aplicações.

### Formato e decisões em aberto

- **Formato.** O título aprovado está em inglês. O relatório final da disciplina exige o template ACM. A relação entre o relatório e o manuscrito, e o veículo de submissão, ainda estão a definir.
- **Decisões em aberto:**
  - o peso dos critérios de adequação na narrativa (caracterização contínua ou classificação);
  - as correções que as revisões independentes pedem nas interpretações do X6 e do X1;
  - a extensão à A100 e à H200;
  - a variabilidade entre nós.

## Detalhamento por etapa

| Etapa macro | Subetapa | Atividade | Status | Evidências produzidas | Próximo passo |
|---|---|---|---|---|---|
| M0 Planejamento | Programa e plano | DEC-078, DEC-079, [plano](11-plano-execucao-pesquisa.md), [programa](12-programa-cientifico-mestrado.md), matriz de cobertura | concluído e validado | `3c82c1a` | Atualizar a matriz a cada evidência |
| M0 | Governança | DEC-080: fases, códigos V/X, critérios G1–G7, este acompanhamento | concluído e validado | Plano, [validações](../validations/index.qmd), [diário](../lab-notebook/index.qmd) | — |
| M1 Desenvolvimento | Infraestrutura | Correções do ReproHPC (afinidade, escrita delimitada, trava pareada, readback, preparo por aplicação) | concluído e validado | 495 testes do ReproHPC; smoke v4 18/18 | — |
| M1 | Infraestrutura | Sondas de clock sem campos finais (`bf02639`) | concluído e validado | `841694.43`: checksum igual com e sem campo final nas duas cargas | — |
| M1 | Análise em R | Motivo da adequação indeterminada; perda na soma vs. na escrita | concluído e validado | `bb4750a`; 170 testes | — |
| M1 | Análise em R | Energia elegível (DEC-084) e dimensionamento da energia no R5 (DEC-085) | concluído e validado | Regra no plano e no contrato; tabelas `energia_elegibilidade` e `regra_sessoes_energia`; 196 testes | — |
| M1 | Análise em R | Clock SM alcançado e potência por alocação (protocolo do R5) | concluído e validado | Consolidação recalcula o clock médio de `nvml_samples.csv` e confere com o resumo do executor; tabela `clock_potencia_alocacao` no caderno do R5; recontagem igual nas 36 tentativas da 1ª alocação do `grace2`; 198 testes | — |
| M1 | Análise | Finalização de execuções congeladas depois da realocação | concluído e validado | `3b428a7`; teste de regressão; V06 finalizada | — |
| M1 | Análise | Consolidação de execuções com forma de bloco (DEC-083) | concluído e validado | `9e0938d`: registro da forma conferido com sua origem na revisão do ensaio; 199 testes | — |
| M1 | Análise em R | Invariante de tempo pela mesma simulação (DEC-086) | concluído e validado | `eb8af34`: `kernel_region_s ≤ time_total_s`; o teste cobre os dois sentidos; 199 testes; reanálise do `grace2` sem violações (`38e2692`) | — |
| M1 | Ferramentas | HPCAtlas: Grid'5000 invisível com acesso não renovado | concluído e validado | `e153613`, `88e8144`, `4e76d8a`; 133 + 500 testes; estado real: 951 nós marcados em cache, 535 acessíveis após reverificação | — |
| M1 | Ferramentas | Executor de encadeamentos no nó alocado, sem VS Code | concluído e validado | `3dc81e5`, `0795690`, `008e4ca` (`--after`); filas V06→V07 e V12→V11 em `841694` | — |
| M1 | Infraestrutura | Regime de orçamento de potência (DEC-081, em vigor) | concluído e validado | ReproHPC `d878050`, `3362fd7` e `b8df9c5`; estudo `f434bc6` e `20f852a`; duas emendas ao critério 4 registradas antes das novas coletas. Smokes aprovados nos cinco critérios: `tupi2` `842925` (18/18, 2.775/10.251 MHz a 450 W, recibos `63943e46…`) e `grace2` `842924` (18/18, 2.490/9.001 MHz a 350 W, 14 linhas no limite de potência, recibos `22ec8eb9…`) | R5 e X sob o orçamento |
| M1 | Infraestrutura | Janela de ~1 s para quedas de clock sob o orçamento (DEC-087) | concluído e validado | ReproHPC `dfdc23a` com testes (518); estudo `9d8438f`; emenda no README do R5; R5 do `tupi2` completo sob a regra (108/108), sem acionar a janela de duas leituras | — |
| M1 | Infraestrutura | Base do bundle de código para os clusters | concluído e validado | `4825b23`, `e77165a`: `paper1-bundle-base` em `8f82c54` no PCAD e em Lille; bundle de ~2 KB aplicado nos dois; 199 testes | Avançar a base quando o bundle se aproximar de 1 MB |
| M1 | Estratégias novas | A1 e C2 (pré-requisitos do X1): formatos (E, M) na execução | concluído e validado | `67664ab` e `3c64434`: codec em execução (`fp_encode_rt`), políticas `exmy` e `exmynd` no Fletcher (estado e coeficientes) e estratégia `exmyd` no HotSpot3D (estado e incremento). Host: 35 milhões de verificações iguais aos templates e a um oráculo independente; conversões de host do CUDA iguais em todo float (FP16, BF16). SASS das instâncias existentes inalterado; kernel lógico só com FP32 e inteiros. CTest na GPU (`tupi6`): `843461` (`3c64434`) passou 34 de 34. Integração no esquema 3 do catálogo (`f648b7d`), com 102 entradas para a V20 (DEC-093), validadas no pipeline pela V20 (`f0876ca0…`). Para o X1: contagem dos incrementos zerados e fora da faixa no HotSpot3D (`numerical_diagnostics.increment`) e 25 células do cruzamento (`5544b64`); CTest 34/34 da revisão `71f6cf0` (`843514`) | — |
| M1 | Estratégias novas | C1 (pré-requisito do X2): leapfrog incremental do Fletcher | concluído e validado | `5c38f6d`: políticas `exmyi` e `fp64i`, com estado p e incremento de meio passo u em buffers próprios, formatos (E, M) e RN/SR próprios no `exmyi`, fonte em p e em u. SASS dos binários existentes inalterado; kernels do `exmyi` sem FP64. CTest `843586` (`244b119`, `tupi2`): 35/35; `fp64i` a 6,4 × 10⁻¹⁶ (`p`) e 8,5 × 10⁻¹⁶ (`q`) do `fp64` no fim e no máximo 7,8 × 10⁻¹⁶ ao longo do tempo; `exmyi` FP32 com o erro do `fp32` (2,24 × 10⁻⁶ contra 2,32 × 10⁻⁶) | Diagnóstico da H1 (perda contra \|δ\|/gap) e desenho do X2; as entradas do catálogo saem da grade do X2 |
| M1 | Instrumentação | Diagnóstico da H1 do X2: perda das atualizações contra \|δ\|/gap | concluído e validado | `1625bf3`: histograma por oitava de \|δ\|/gap nas escritas dos formatos lógicos, com previsão RN, esperança SR (em ponto fixo, `8f8b3cd`) e saturações; `update_gap.csv` na análise. Só os kernels lógicos mudaram (SASS conferido); 998.128 verificações novas da distância direcional no host. CTest `843595` (`9c4f2d0`, `tupi4`): 36/36. Razão de amplitude e correlação no `stencil_compare` (`d0fdcd9`, 31/31 local) | — |
| M1 | Estratégias novas | C4 (SR por posição) | concluído e validado nas posições de incremento e escrita | O `exmyi` (Fletcher, C1) e o `exmyd` (HotSpot3D) arredondam estado e incremento com formatos e modos (RN ou SR) próprios e sorteios independentes; validados nos CTests `843586` e `843595`. A acumulação reduzida (somas parciais do estêncil) fica como extensão (DEC-095) | Usado na V21 e no X2 |
| M1 | Estratégias novas | A2, B1 | pendente | — | Seguem os experimentos que habilitam (X3–X5) |
| M1 | Tensor Cores | Auditoria do estado da arte e ablação `tc16faces` | em andamento | [Auditoria](precision-implementation.md#auditoria-de-tensorização-do-paper-1); `tc16faces` mais lento | V10: coalescência, mapeamento, 2:4 |
| M2 Ambiente | Tupi (RTX 4090) | V02 smoke nativo completo | concluído e validado | `841694.31`: 18/18, recibos idênticos em duas cópias, trava gráfica 2.490 MHz | — |
| M2 | Tupi | V12 trava pareada memória + gráfico | concluído e validado | Correção do PCAD; `841694.49`: 10.251/2.490 MHz em 162 de 162 amostras; `gpu_powerlimit` OK; ReproHPC `3af5f6e` | — |
| M2 | Grace (L40S) | V18 smoke | concluído e validado | `841690` e `841744`: 4/4 linhas; trava pareada 2.490/9.001 MHz verificada e reverificada na retomada; recibos idênticos nas duas cópias | — |
| M2 | Grace (L40S) | V02 smoke nativo ARM64 | concluído e validado | `841752`: CTest 31/31 e 18/18; recibos idênticos (`a71a6c19…`); trava de 885/9.001 MHz; varredura `841760`: HotSpot3D FP32 1024² atinge 350 W até 1.050 MHz, Fletcher segura 2.100 MHz; calibração corrigida (`a510f77`) e conferida no `841761` (900/9.001 MHz verificada nas nove linhas, 18/18) | Trava por carga descartada; orçamento de potência validado no `842924` (DEC-081) |
| M2 | A100 | V03 aceite no `chuc` | concluído e validado | `2255146` no `chuc-1`: 4/4 linhas, só a GPU 0, build SM80, controles de CPU aplicados e restaurados, recibo `dcdbc8b9…` em duas cópias. Antes: `2255142` parou na frequência nominal da AMD (corrigida no ReproHPC `1104e91`); `2253875`: solver recusado pelo intérprete; driver corrigido `1e9b672`. Ensaio na V100: `2254076` sem driver (`debian13-big` só tem módulos abertos, CC ≥ 7,5); `2255132` com `debiannvlegacy13-big` (driver `6b4aecd`): implantação, provisionamento, CPython fixado, imagem, build SM70 e controles de CPU OK; 1º ensaio inválido pela corrida de afinidade na partida do contêiner (corrigida no ReproHPC `93c0877`; o driver fixava `8a56cc7`); as duas GPUs entraram no contêiner. `2255135` (driver `bda0199`, ReproHPC `d878050`, só a GPU 0): 4/4 linhas, controles restaurados, recibo `1584662f…` em duas cópias | V15 em SM80 numa alocação própria, exigida antes da primeira validação numérica no `chuc` (DEC-100) |
| M2 | H200 | V19 aceite no `chicoree` | pendente | — | Planejar janela `exotic` |
| M2 | Custódia | V16 duas cópias verificadas | em andamento | V02 (Tupi e Grace), V05–V09 e V18: recibos idênticos local × PCAD; V03 e ensaios na V100: recibos idênticos local × Lille (manifesto `80904f1b…`). Também idênticos local × PCAD: smokes do orçamento `842925` e `842924`, piloto de energia `842926` (manifesto `45888a1f…`), V06b (`0b2238c6…`), V11b nos dois nós (`158a5db4…` e `4625cb83…`), R5 nos dois nós (`5df9bf37…` e `1155ef9b…`; a execução parada, `98850060…`), V20 (`177a329e…`), X6 (`0e8cc3fe…` e `fc74996e…`), X1 (`63e2f2d4…`) e a secundária no `tupi2` (`aaa7d928…`) | Secundária no `grace2`. Pacotes científicos em Git LFS no GitHub desde 07/12: X1, X2, X6 (`tupi2`, `grace2`) e secundária (`tupi2`), com SHA-256 iguais aos dos testes e volta completa conferida num clone novo |
| M3 Validação numérica | Corretude | V15, 31 testes CUDA | em andamento | SM89 aprovado no Tupi (`.17`, `.31`, `.54`) e no Grace ARM64 (`841752`) | SM80 (A100) e SM90 (H200) |
| M3 | Referências | V05 refinamento horizontal | concluído e validado | Oráculo analítico; ordem 1,0001 e 1,9981 | — |
| M3 | Referências | V06 refinamento temporal | concluído e validado | `841694.39`; HotSpot ordem 1,0000; Fletcher 1,19 (`p`, `q`); edição `755153c2`; V06b `842900` (DEC-082): modelo de dois termos validado (viés 3,3% em `p` e `q`; ordem 1,19 → 1,10), recibos `0b2238c6…` em duas cópias | — |
| M3 | Triagem | V07 adequação nas cargas âncora | concluído e validado | `841694.40`: 23/23; DEC-046 atendida por 7 políticas do Fletcher e 2 do HotSpot3D; edição `54eda4d3` | Base da seleção de políticas dos X |
| M3 | Instrumentação | V08 sonda de incrementos | concluído e validado | 40/40; zero armazenamentos divergentes | Base do X2 |
| M4 Desempenho | Perfil | V09 harness Nsight | concluído e validado | 10/10; controle `fp32mixed` reproduz o tráfego do FP32 | Base do X3 |
| M4 | Baselines | V11 forma de bloco | concluído e validado | HotSpot: `128×1` FP64 −34,9% na malha pequena; Fletcher (`841694.44`): `16×8` −49% no FP64 de 40³, `32×4` −25% no FP64 de 184³, bits iguais; perfis (`.55` e `.57`): distribuição de CTAs e equilíbrio dos SMs nas duas aplicações, sem limite de registradores. DEC-083 implementada (`fd32565`); V11b no L40S (`842977`, 162/162 válidos, recibos `158a5db4…`): Fletcher FP32 64×4, BF16 e E4M3 32×4, FP64 e HotSpot3D originais; V11b na RTX 4090 (`842948`, 162/162 válidos, recibos `4625cb83…`): Fletcher FP64 16×8, BF16 e E4M3 32×4, FP32 e HotSpot3D originais; tabelas congeladas | — |
| M5 Método | Piloto | V13 R5 | concluído e validado | `grace2`: 108/108 válidos (`842994`–`842996`), 2.490/9.001 MHz a 350 W, recibos `5df9bf37…`, análise `a4523691…` (DEC-086). `tupi2`: 108/108 válidos sob a DEC-087 (`843293`–`843295`), 2.790/10.251 MHz a 450 W, recibos `1155ef9b…`, análise `9dad772c…` (DEC-088); a execução parada (`843004`) fica preservada, recibos `98850060…`. DEC-089: 7 alocações × 2 blocos por nó, semente 20261204; meta de 0,5% no ajuste completo (pior 0,40%) e nos 24 ajustes sem uma alocação (pior 0,48%) | Emendar a definição dos X e estimar as horas de GPU |
| M5 | Triagem | V20 grade E/M do A1 e do C2 (DEC-093) | concluído e validado | Execução `f0876ca0…` no `tupi6` (`843472`–`843474`, 06/12): 108/108 linhas aceitas, controles E8M23 do Fletcher iguais ao `fp32` bit a bit, `fp64` com erro zero, CTest 34/34; recibos idênticos local × PCAD (`177a329e…`); edição `c56433b2…` ([caderno](../validations/precision-exmy-triage/index.qmd)). Fletcher: estado com transição entre E8M8 (0,127) e E8M9 (0,069) e erro caindo ~2× por bit até o piso do FP32; coeficientes entre E8M6 (0,41) e E8M7 (0,090), com erro não monótono em M (meio homogêneo). HotSpot3D: estado com RN estagna até 15 bits (99,5–100% das escritas perdem a atualização); com SR, de 24 a 0,075 K, sem atender; incremento com SR entre E5M3 e E5M4 e com RN entre E5M8 e E5M9; o FP32 centrado (controle) erra 1,8 × 10⁻⁵ K e atende. As duas execuções paradas (`e4660f58…` e `0e3f6e9c…`) ficam preservadas e fora da análise | Base do X1 (DEC-094), já coletado e finalizado |
| M5 | Triagem | V21 triagem do X2 (DEC-095) | concluído e validado | Execução `ce987549…` no `tupi4` (`843619`–`843621`): 148/148 linhas, CTest 36/36, recibos idênticos local × PCAD (`ef81628e…`). Edição `a6711e80…` ([caderno](../validations/precision-x2-triage/index.qmd)). Fletcher: SR com cerca de √2 do RMS do RN (log₂ de 0,39 a 0,54); HotSpot3D: SR de 16 a 300 vezes melhor, com o erro do RN quase todo viés; estagnação só em M = 10; até 5 sementes para a razão, 13 para o viés e 20 para a amplitude | Desenho do X2, para a sua decisão |
| M5 | Diagnóstico | V23 diagnósticos das revisões independentes (itens a, b e c) | concluído e validado | Protocolo `1e06141`; passo `v23-843694-3` (`b872d09`, `tupi1`, 17h46–18h47 UTC de 07/12); manifesto idêntico nas duas cópias (`b41f7c31…`). (a) CPU de 2,1 para 1,2 GHz sem efeito (≤ 0,5%); CUDA Graph −7 a −9% na 512² e −1 a −2% na 1024². (b) `fp32mixed`/`fp32` ≤ 1,03. (c) X1 reproduzido (46/46, até 3,4 × 10⁻¹⁴); as transições do incremento mudam com o horizonte (SR 1024²: > 8, 8, 6, 3 bits em 2.500 a 10.000 passos). Desvio: o clock SM ficou em 2.535 MHz, não nos 2.790 pedidos ([resultados](../validations/review-diagnostics/README.md)) | Levar às decisões sobre as revisões |
| M5 | Energia | V14 M1 | concluído e validado | Piloto `841694.60` (trava fixa, `tupi2`): contador × integral até 2,4% com 10 s e 0,5% com 60 s; com 2 s, até 34%. DEC-084: regiões ≥ 30 s e concordância ≤ 2%. Piloto `842926` sob o orçamento (`grace2`): 18/18 regiões de 30 e 60 s dentro de 2% (máximo 1,27%); 5 s até 2,56% | DEC-085: R5 e X com regiões de 30 s; energia elegível entra no dimensionamento do R5 |
| M6 Ciência | X1–X8 | Experimentos do Paper 1 | em andamento | X6, X1 e X2 finalizados, com a revisão científica pendente | X3–X5 com pilotos próprios; X7 depois de X1–X5; X8 sobre o V14 |
| M6 | X1 | Registro, coleta e análise | concluído; revisão científica pendente | Registrado em 06/12 (`d049b7a`, tag local `x1-registrado`) depois do CTest 34/34 (`843514`) e da sua aprovação (G7). Execução `17a71e93…` no `tupi6` (`843516` e `843517`, das 17h37 às 19h12 UTC): 306/306 linhas, controles e repetições de determinismo como registrados, recibos idênticos local × PCAD (`63e2f2d4…`). Edição `83c9ae2a…` (análise `79d84bc`, confirmatória; a primeira, `ddd048f8…`, contava as repetições em dobro e foi corrigida sem mudar os vereditos). H4 confirmada nas cargas retidas para o estado do Fletcher (−1,004) e o estado e o incremento do HotSpot3D com SR (−0,980 e −0,988); inconclusiva no incremento com RN. H3 confirmada (mediana de log₂ da razão −0,003, nenhuma célula fora da faixa) | Sua revisão científica da interpretação no [caderno](../lab-notebook/precision-boundaries/index.qmd). Revisão independente de 07/12 registrada ([relatório](revisoes-independentes/2026-12-07-x1.md)), com achados à espera das suas decisões |
| M6 | X2 | Registro, coleta e análise | concluído; revisão científica pendente | Desenho na DEC-097 (H1 reformulada para o viés do RN; H2 com a razão √2), registrado em `e97a5ac`. Execução `01a0b5bc…` no `tupi4` (`843684`–`843685`, de 14h22 a 18h26 UTC de 07/12): 230/230 linhas; recibos idênticos local × PCAD (`a09008f4…`); todas as verificações passaram. Edição `91caf090…`: a H2 confirma nas três posições (24/24 células); a H1 confirma no incremento (4/4) e fica inconclusiva na escrita (3 confirmam; E8M13 contraria com viés RN de 0,826 do RMS); o IC do viés SR fica dentro de ±0,1 do RMS RN nas 8 células | Sua revisão científica dos [resultados](../lab-notebook/precision-placement/index.qmd) |
| M6 | X6 | Registro, coleta e análise | concluído; revisão científica pendente | Registrado em 05/12 (`d0c9f2c`, tag local `x6-registrado`), com a secundária de trava fixa (DEC-091). Prontidão G1–G7 ([registro](../experiments/precision-tradeoff/prontidao.md)); G2 pela DEC-092. Cadeias de 7 alocações em 06/12: `tupi2` `843431`–`843437` (`8575d62d…`, das 07h05 às 11h01 UTC) e `grace2` `843438`–`843444` (`4bea352d…`, das 11h41 às 14h47 UTC). Brutos atestados nas duas cópias (`0e8cc3fe…`, 477 MB; `fc74996e…`, 745 MB). Edição `b3f0d850…` (análise `10791bd`, ReproHPC `dfdc23a`, na worktree congelada `x6-secundaria-base`): 504/504 ensaios válidos e precisão dentro da meta de 0,5%. P9-H3 confirmada nas 12 combinações. P9-H2b: só FP32 e FP64 atendem no Fletcher, e só FP64 no HotSpot3D. Fletcher BF16 em 0,705–0,766 do tempo do FP32 e E4M3 em 0,848–0,935; HotSpot3D reduzido em 0,80–0,93 na 512² e, na 1024², em 0,20–0,22 no `tupi2` e 0,56–0,58 no `grace2` | Secundária: `tupi2` completa (`843501`–`843503`, `fb9301a8…`, recibos `aaa7d928…`). No `grace2`, a execução `69fee071…` parou (`843504`): a trava de 960 MHz, verificada por 5 s, passou do limite de 350 W no HotSpot3D FP32 1024². Pela DEC-096, a execução `beb6d88e…`, com verificação de 30 s por carga num grupo novo (branch `x6-secundaria-emenda`, ReproHPC `f74466e`), está na fila do `grace2` (`843634`, `843639`, `843640`). Depois: buscar, atestar e finalizar a secundária com `--budget-analysis` na edição `b3f0d850…`. Sua revisão científica da interpretação no [caderno](../lab-notebook/precision-tradeoff/index.qmd). Revisão independente de 07/12 registrada ([relatório](revisoes-independentes/2026-12-07-x6.md)), com achados à espera das suas decisões |
| M7 Síntese | Artigo e artefato | — | pendente | — | — |
