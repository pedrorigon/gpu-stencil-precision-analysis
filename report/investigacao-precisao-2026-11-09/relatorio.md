# Investigação de precisão no Fletcher e no HotSpot3D

**Diagnóstico dos resultados, contrato aritmético e projeto de caminhos Tensor Core**  
GPU Stencil Precision Analysis · INF01146 · PPGC/UFRGS  
Data da investigação: **9 de novembro de 2026**

## 1. Conclusões sustentadas pela investigação

As imagens suspeitas correspondem a alterações reais dos estados calculados. Não são explicadas apenas pela escala de cores. Há, entretanto, **mecanismos diferentes** por trás de imagens igualmente ruins: perda de propagação por quantização, estagnação, amplificação de modos espúrios, saturação e ruído acumulado. Corrigir um conversor não torna automaticamente um formato de quatro bits suficiente para uma onda de alta ordem.

**[VALIDADO — dados e análise do código]** Os principais achados são:

1. **Fletcher BF16 uniforme viola uma propriedade estrutural do operador.** Os pesos da segunda derivada, arredondados para BF16, somam **+0,006195068359375** em vez de zero. Um campo constante produz derivada positiva. O símbolo de Fourier desse operador arredondado fica positivo para modos longos. É um mecanismo concreto de instabilidade numérica; sua contribuição quantitativa na execução completa ainda exige uma ablação. No estado final da campanha de propagação, o máximo absoluto do campo completo é **4.224**, contra **0,0116806** do FP64.
2. **Fletcher Q8 e os formatos muito pequenos com RN não conseguem representar boa parte da onda.** Com a escala atual, o passo de Q8 é aproximadamente **0,063**; E3M3 tem primeiro valor positivo físico **0,015625**; E2M1 tem primeiro valor **1**. A onda final de referência tem amplitude de aproximadamente **0,0117**. A supressão de incrementos e de vizinhos fracos explica o confinamento a uma região central e a perda da frente. E2M1 com RN está **inteiramente zerado nos planos xz em 0,4 e 0,5 s**.
3. **SR não recupera informação gratuitamente.** Nos modos mais grosseiros do Fletcher, o arredondamento estocástico espalha perturbações e pode levar à saturação. Q6+SR termina com valores de módulo 8. As repetições temporais do leapfrog acumulam esses erros; uma frente ainda visível não prova fidelidade.
4. **Há um defeito demonstrável no conversor SR compartilhado.** `fp_encode` devolve zero incondicionalmente quando `shift > 31`. Para uma entrada igual a 1/1024 do primeiro valor positivo do formato, a probabilidade correta de arredondar para esse valor é 1/1024; a implementação devolve zero para qualquer sorteio. Afeta o contrato de SR de ambos os benchmarks. Não foi demonstrado que esse defeito seja a causa dominante do ruído macroscópico.
5. **HotSpot3D FP8 absoluto tem escala inadequada para a trajetória.** Na malha 248³, ambos os codecs absolutos representam temperaturas somente entre **274 e 386 K**. A referência termina entre **81,0863 e 83,8039 K**. E4M3 termina com **100% das células no limite inferior de 274 K**; E5M2 estagna em **298 K** antes de saturar. Aqui existe uma falha de seleção da faixa, além da limitação de resolução.
6. **Grande parte do catálogo é armazenamento reduzido com computação FP32.** Isso inclui os atuais FP8, FP4–FP7 e Q do Fletcher e os codecs `d/dsr` do HotSpot3D. Há operações inteiras em alguns codecs, mas os produtos do stencil continuam FP32. Não constituem aritmética integral de poucos bits. BF16 uniforme e FP16/BF16 uniformes do HotSpot3D são casos distintos e efetivamente arredondam as operações na precisão declarada.
7. **Tensor Cores são viáveis como nova implementação de kernel, não como troca de tipo.** Há literatura experimental sobre stencils matricizados e sobre emulação FP64 na própria RTX 4090. Contudo, a 4090 tem apenas cerca de **2×** o pico FP32 convencional para Tensor FP16/BF16 com acumulação FP32, e **1×** para TF32 denso. Uma transformação simples de uma derivada de raio quatro já pode inflar o trabalho em **3,56×**. Os caminhos mais promissores precisam reduzir redundância, explorar reutilização/fusão ou atacar o FP64 caro com emulação inteira; apenas inserir MMA não garante aceleração.

**Escopo executado:** inspeção de código e testes existentes; leitura programática de **3.800 planos** (38 estratégias × 100 checkpoints); comparação das 38 estratégias nos estados gravados e nas imagens; análise dos resultados das 42 estratégias do HotSpot3D; verificações numéricas no host; pesquisa em documentação e artigos primários. **Nenhum kernel, teste, runner ou configuração de experimento foi alterado. Nenhum novo benchmark GPU foi executado.** As propostas seguintes são projetos de implementação e critérios de validação, não correções já aplicadas.

## 2. Evidências, ambiente e limites de interpretação

### 2.1 Fontes do projeto e rastreabilidade

**[OFICIAL]** `references/oficiais/descricao-trabalho.pdf`, seção 3, exige progresso experimental, validação dos métodos, resultados e dificuldades na Etapa 2. A exigência não determina um kernel Tensor Core nem todos os formatos desta ampliação. **[ETAPA 1]** `references/oficiais/etapa-1-atualizada.pdf` estabelece stencils em GPUs NVIDIA, comparação com FP64 nativo/emulado e análise de desempenho, recursos e fidelidade. A expansão computacional deste relatório atende ao pedido atual do usuário; não altera silenciosamente essas fontes.

**[AULA]** A separação entre coleta controlada e análise posterior, o desenho por código e a preservação dos dados seguem a síntese rastreável em `docs/03-fundamentacao-metodologica.md`. **[PROPOSTA]** Os testes e desenhos novos das seções 11–13 são recomendações desta investigação. Não são critérios oficiais acrescentados à disciplina.

As fontes de resultados principais são:

| Fonte local | Conteúdo utilizado | Limite |
|---|---|---|
| `data/tupi5/execucoes.csv` | 6.254 execuções selecionadas: 600 de referência, 4.054 de escalabilidade, 1.600 de variabilidade | Experimentos e clocks diferentes não foram misturados em um único speedup |
| `data/tupi5/PROVENIENCIA.md` e `MANIFEST.sha256` | Campanhas, commits e integridade dos 50 arquivos consolidados | Manifesto dos dados textuais; não é hash de cada voxel bruto |
| `data/raw/propagation_tupi5_20261108T194246Z/` | 38 execuções Fletcher, 100 checkpoints por estratégia, planos e volume amostrado | Instrumentação de validação; **não usar seus tempos como benchmark** |
| `data/tupi5/propagacao_erro.csv` | Erros das amostras de propagação contra FP64 | Amostragem regular do volume, não todas as células |
| `data/tupi5/erro_evolucao_hotspot3d.csv` | Evolução temporal em 512×512×8, até 20.000 passos | Não generalizar seu comportamento para toda geometria |
| `results/etapa2/tables/` e `report/etapa2/pre_relatorio.tex` | Análise existente, tempos, erros, tolerâncias e controles | A classificação científica foi reavaliada; nomes de formatos não bastam |

O pré-relatório foi usado como síntese dos resultados. Diagnósticos de implementação foram confrontados com os fontes, não deduzidos de legendas de gráficos.

### 2.2 Plataforma e condições

**[VALIDADO — metadados existentes]** As campanhas analisadas rodaram no **tupi5, RTX 4090, SM 8.9**, CUDA runtime 12.9; a campanha de propagação registra o commit `79cbfa34e51dc91db66244d25079b3d312cb41db`, árvore limpa. As campanhas consolidadas também incluem `4d9d26d` e `a074f2f`; a proveniência mantém essa distinção. O código numérico atual foi comparado com o da propagação: as diferenças encontradas nesses diretórios são de instrumentação/metadados, não dos operadores ou codecs investigados.

O computador local tem **RTX 3070, SM 8.6, 8 GiB**, driver 595.99.02. Essa disponibilidade não equivale à plataforma dos resultados. Não se extrapolou suporte a FP8 tensorial da 4090 para a 3070.

Na propagação Fletcher: interior 248³, domínio alocado 288³, raio 4, absorvedor 16, espaçamentos 12,5, 500 passos, `dt = 0,0010000000474974513`, amostras a cada cinco passos. O plano xz passa pela fonte; o volume amostrado usa stride 2. A campanha grava `timing_comparable=false`.

Nos dados de tempo, os controles já registrados incluem GPU exclusiva, aquecimento, afinidade em CPUs 13 e 15, clocks observados, código identificado e eventos CUDA. A tabela de controles registra todas as 6.254 execuções na trava selecionada e nenhuma ocorrência de limitação de clock. Os clocks de referência e de escalabilidade foram escolhidos em sessões diferentes; a tabela de 248³ usa as **20 repetições de variabilidade da mesma sessão**. Erros de 248³ são resumidos separadamente a partir das linhas com comparação numérica disponível.

### 2.3 O que foi verificado nas imagens e nos binários

Os GIFs disponíveis mostram 16 estratégias selecionadas em quatro montagens. O conjunto de checkpoints e vídeos cobre as 38. Para evitar concluir sobre modos ausentes das montagens, foram lidos todos os 100 planos xz de cada modo, geradas as duas pranchas abaixo e examinada a evolução de mecanismos representativos. Os quatro GIFs foram também abertos, conferidos em seus 50 quadros e inspecionados em instantes sincronizados; a auditoria está em `dados/gifs_verificacao.json`.

![Campo p das 38 estratégias no plano xz em aproximadamente 0,4 s. Escala linear comum; valores maiores saturam a cor.](figuras/fletcher_campo_38_t040.png)

![Diferença absoluta das 38 estratégias contra FP64 no mesmo instante e plano. Escala logarítmica comum.](figuras/fletcher_erro_38_t040.png)

A decodificação respeita o manifesto: FP64/DW32 são exportados como `f64`; FP16 como `f16`; BF16 como seus bits de 16 bits; FP8 sem escala como códigos nativos; os codecs escalados e Q são exportados **já decodificados em FP32**. Aplicar escala novamente seria um erro de análise; isso não foi feito. O leitor independente de BF16 reconstruiu os bits FP32 por deslocamento de 16 posições. O exportador atual grava somente a componente **p**, inclusive no arquivo final; o estado q não tem evidência espacial equivalente nestes arquivos. Assim, finitude e erro medidos de p não aprovam automaticamente q.

Os vídeos/GIFs usam escala asinh comum para `p` e logaritmo para a diferença. A figura fornecida pelo usuário usa uma escala linear estreita, comparável à prancha deste relatório. Em nenhuma delas a saturação da cor permite inferir a amplitude real. Uma imagem toda azul pode representar −0,02 ou −4.224. A estatística dos binários resolve essa ambiguidade. Preto no mapa de diferença também inclui erros abaixo do piso gráfico; não prova identidade bit a bit.

**Limite específico do HotSpot3D:** a campanha de planos/GIFs está implementada somente para Fletcher. Há erros, estatísticas e checkpoints numéricos de HotSpot3D, mas não um conjunto equivalente de GIFs de campo neste material. Não se atribui uma validação visual inexistente ao HotSpot3D, cujo campo físico é temperatura, e não o par de ondas `p/q`.

### 2.4 Métricas e critérios distintos

Para os novos planos, foram calculados `||p−p64||₂/||p64||₂`, similaridade cosseno, amplitude, fração não nula e extensão do suporte acima de um limiar exploratório. Cosseno mede alinhamento dos vetores, não igualdade de amplitudes. Métricas de suporte dependem do limiar e não substituem erro quantitativo. A soma de quadrados de amplitudes **não foi chamada de energia física** do sistema TTI.

As tabelas distinguem **erro do plano**, **erro do volume amostrado** e **erro do estado completo**. Não são intercambiáveis. A referência FP64 é computacional: o Fletcher constrói o modelo e várias entradas no host originalmente em float, mesmo quando o cálculo do campo é FP64. Comparar contra FP64 não valida sozinho física, discretização ou parâmetros de entrada.

O critério de aplicação já usado é **erro máximo de 0,001 K** no HotSpot3D e **erro máximo dividido pelo máximo absoluto da referência ≤ 0,1** no Fletcher. O segundo não é uma tolerância L2 de 10%. O limite de L2 derivado da análise temporal do Fletcher 248³ é aproximadamente **0,01105184**, sob as hipóteses da extrapolação existente. No HotSpot3D cúbico, diferenças de cerca de 10⁻¹⁴ e ordem observada negativa tornam a extrapolação de Richardson inconclusiva; um limite negativo não deve ser usado como teste de aprovação.

## 3. Fletcher: operador implementado e classificação das 38 estratégias

### 3.1 Equação realmente avaliada

`src/fletcher/include/derivatives.hpp:54` aplica, em cada eixo, a segunda derivada de oitava ordem:

\[
D_{ss}u_i=\frac{1}{h_s^2}\left[K_0u_i+\sum_{j=1}^4 K_j(u_{i+j}+u_{i-j})\right],
\quad K=(-205/72,8/5,-1/5,8/315,-1/560).
\]

`derCross`, a partir da linha 66, avalia as derivadas mistas com deslocamentos até quatro em dois eixos. As tabelas correspondem, em aritmética real, ao produto dos operadores de primeira derivada com pesos nos deslocamentos positivos `(4/5, −1/5, 4/105, −1/280)` e antissimetria espacial.

`src/fletcher/include/physics.hpp:17` combina seis derivadas por campo em `h1`, `h2`, acopla `p` e `q` pelos coeficientes do meio e aplica:

\[
u^{n+1}=2u^n-u^{n-1}+\Delta t^2 R(u^n).
\]

As dez matrizes de coeficientes do modelo podem variar no espaço, inclusive no absorvedor. Não é correto substituir o kernel inteiro por uma convolução escalar constante. A fonte é injetada **antes** da propagação no estado corrente; o resultado escreve no buffer anterior e então os ponteiros são trocados. Os halos externos não são atualizados pelo stencil. Esses contratos devem permanecer explícitos em qualquer novo caminho.

### 3.2 Classificação baseada no que foi observado

A classificação abaixo é do **caso 248³, 0,5 s**, com atenção ao instante 0,4 s mostrado pelo usuário. Não declara adequação universal de um formato. Os grupos são: **R**, controles próximos da referência; **A**, frente preservada com perda; **M**, frente parcialmente visível, mas erro dominante; **P**, confinamento/apagamento; **N**, ruído espalhado/saturação; **I**, instabilidade estrutural suspeita com mecanismo identificado. O erro e o cosseno da tabela são do **plano xz em 0,5 s**.

| ID | Grupo | Armazenamento / cálculo | L2 plano 0,5 s | Cosseno | Máx. abs. plano |
|---|:---:|---|---:|---:|---:|
| `fp64` | R | fp64 / fp64 | 0 | 1.00000 | 0.01165 |
| `fp32` | R | fp32 / fp32 | 3.795e−5 | 1.00000 | 0.01165 |
| `fp16s` | A | fp16 / fp32 | 0.01089 | 0.99994 | 0.01173 |
| `bf16s` | A | bf16 / fp32 | 0.09195 | 0.99582 | 0.01251 |
| `bf16` | I | bf16 / bf16 | 3.307e+5 | 0.00035 | 4192 |
| `fp8e4m3s` | P | fp8-e4m3 / fp32 | 4.146 | 0.00012 | 0.1094 |
| `fp8e5m2s` | M | fp8-e5m2 / fp32 | 24.22 | -0.00098 | 2 |
| `fp32mbf16` | A | fp32 / fp32 | 0.02661 | 0.99965 | 0.01153 |
| `fp16smbf16` | A | fp16 / fp32 | 0.02871 | 0.99959 | 0.01164 |
| `bf16smbf16` | A | bf16 / fp32 | 0.09329 | 0.99575 | 0.01343 |
| `fp16ssr` | A | fp16 / fp32 | 0.01594 | 0.99987 | 0.01176 |
| `bf16ssr` | A | bf16 / fp32 | 0.124 | 0.99232 | 0.01245 |
| `fp8e4m3z` | M | fp8-e4m3 / fp32 | 2.867 | -0.05276 | 0.07812 |
| `fp8e4m3zsr` | M | fp8-e4m3 / fp32 | 9.112 | 0.11321 | 0.4062 |
| `fp8e5m2z` | M | fp8-e5m2 / fp32 | 62.95 | 0.00262 | 6 |
| `fp8e5m2zsr` | N | fp8-e5m2 / fp32 | 565.2 | 0.00067 | 14 |
| `fp7e3m3z` | P | fp7-e3m3 / fp32 | 16.96 | 0.01517 | 0.4688 |
| `fp7e3m3zsr` | N | fp7-e3m3 / fp32 | 220.5 | -0.01439 | 6 |
| `fp6e2m3z` | P | fp6-e2m3 / fp32 | 162.3 | -0.00307 | 5.5 |
| `fp6e2m3zsr` | N | fp6-e2m3 / fp32 | 1699 | -0.01093 | 15 |
| `fp6e3m2z` | P | fp6-e3m2 / fp32 | 75.28 | -0.00119 | 4 |
| `fp6e3m2zsr` | N | fp6-e3m2 / fp32 | 2098 | -0.00285 | 14 |
| `fp5e2m2z` | P | fp5-e2m2 / fp32 | 351.5 | 0.00027 | 12 |
| `fp5e2m2zsr` | N | fp5-e2m2 / fp32 | 2151 | -0.01041 | 14 |
| `fp5e3m1z` | P | fp5-e3m1 / fp32 | 240.6 | 0.00048 | 12 |
| `fp5e3m1zsr` | N | fp5-e3m1 / fp32 | 2107 | 0.00270 | 12 |
| `fp4e2m1z` | P | fp4-e2m1 / fp32 | 1 | 0.00000 | 0 |
| `fp4e2m1zsr` | N | fp4-e2m1 / fp32 | 2122 | -0.00041 | 12 |
| `q32` | R | q32 / fp32 | 3.938e−5 | 1.00000 | 0.01165 |
| `q16` | A | q16 / fp32 | 0.8447 | 0.77054 | 0.01636 |
| `q16sr` | M | q16 / fp32 | 1.425 | 0.57638 | 0.0249 |
| `q12sr` | N | q12 / fp32 | 22.23 | 0.03821 | 0.2697 |
| `q8` | P | q8 / fp32 | 48.81 | 0.00007 | 1.449 |
| `q8sr` | N | q8 / fp32 | 345.9 | 0.00735 | 4.913 |
| `q6sr` | N | q6 / fp32 | 1039 | 0.00184 | 8 |
| `q5sr` | N | q5 / fp32 | 1213 | -0.00724 | 8 |
| `q4sr` | N | q4 / fp32 | 1417 | 0.00466 | 8 |
| `dw32` | R | dw32 / dw32 | 1.045e-13 | 1.00000 | 0.01165 |

Os resultados corrigem uma interpretação visual importante: **E4M3 escalado, E5M2 e algumas variantes SR podem conservar uma circunferência perceptível em 0,4 s e, ainda assim, ter erro dominante e baixíssima semelhança vetorial global no plano**. Q16 também preserva a frente, mas seu L2 do plano cresce de 0,575 em 0,4 s para 0,845 em 0,5 s. É inadequado reuni-los aos controles apenas porque o anel pode ser identificado.

![Evolução de seis mecanismos, com a mesma escala em todos os painéis. O início semelhante não garante a trajetória posterior.](figuras/fletcher_evolucao_mecanismos.png)

![Histórico de erro dos 38 modos. As 3.800 amostras mostram quando a divergência emerge.](figuras/fletcher_erro_tempo_38.png)

## 4. Diagnóstico aprofundado do Fletcher

### 4.1 BF16 uniforme: defeito de consistência e amplificação de modos longos

**Evidência direta.** A política `Bf16` em `src/fletcher/include/precision.hpp` escolhe BF16 para campo, tile, cálculo e modelo. Portanto, ela altera simultaneamente quatro fatores. Não é o mesmo experimento que `bf16s`, que mantém o cálculo e modelo FP32. A comparação direta entre ambos não isola uma única causa.

Ao arredondar os cinco pesos para BF16, obtém-se:

| Peso | Valor BF16 exato |
|---|---:|
| K0 | −2,84375 |
| K1 | 1,6015625 |
| K2 | −0,2001953125 |
| K3 | 0,025390625 |
| K4 | −0,0017852783203125 |

A soma `K0 + 2(K1+K2+K3+K4)` é **+0,006195068359375**. Reproduzindo RN BF16 em cada produto/soma na ordem do fonte para `u=1`, a soma parcial é:

`−2,84375 → 0,359375 → −0,041015625 → 0,009765625 → 0,006195068359375`.

Após o fator espacial BF16 de uma malha com h=12,5, a derivada calculada é **3,981590270996094×10⁻⁵**. Em FP32, a mesma verificação dá aproximadamente **−4,0680×10⁻¹⁰**. Em aritmética racional, a derivada da constante é exatamente zero.

**[VALIDADO — análise do operador arredondado]** O símbolo linear 1D

\[
\lambda(k)=\widehat K_0+2\sum_{j=1}^4\widehat K_j\cos(jk)
\]

é positivo aproximadamente em `0 ≤ k < 0,078678 rad/célula`, correspondente a comprimentos de onda acima de aproximadamente **79,86 células**. Para uma equação de onda escalar com autovalor espacial positivo μ, o leapfrog obedece `r²−(2+dt²μ)r+1=0`, com uma raiz maior que um. Isso demonstra a possibilidade de crescimento espúrio por alteração do operador, sem apelar a um erro de indexação.

![Símbolo da segunda derivada com pesos BF16: a faixa positiva introduzida pelo arredondamento é incompatível com o operador de referência.](figuras/bf16_simbolo_fourier.png)

**Limite da conclusão causal.** O TTI completo é acoplado, tem modelo espacial, fonte e absorvedor; a execução BF16 também arredonda cada operação e atualiza estados quantizados. Seu mapa não é um sistema linear de coeficientes constantes. O símbolo acima é uma prova do defeito de consistência do suboperador, **não uma decomposição comprovada de todo o erro de 4.224**. Cancelamento nas derivadas mistas, acoplamento e quantização do modelo também podem contribuir.

**[PROPOSTA — correção numérica]** Avaliar a forma por diferenças:

\[
D_{ss}u_i=\frac{1}{h_s^2}\sum_{j=1}^4 K_j[(u_{i+j}-u_i)+(u_{i-j}-u_i)].
\]

Ela preserva exatamente a derivada zero de um campo constante representável, mesmo com pesos arredondados e operações BF16. Não basta trocar K0 por outro BF16: o valor que fecha a soma dos pesos não precisa ser representável nesse formato. A forma por diferenças evita depender desse fechamento. Ela muda a ordem de arredondamento e deve receber uma estratégia nova, preservando o resultado histórico.

Fazer a ablação fatorial: cálculo BF16/modelo FP32; cálculo FP32/modelo BF16; ambos; e operador original versus forma por diferenças. Testar constantes, funções lineares, modos de Fourier e autovalores do bloco TTI 2×2 antes da fonte impulsiva. Reduzir dt pode servir como diagnóstico de estabilidade, mas **não deve ser usado silenciosamente para esconder a falha** nem alterar o trabalho comparado.

### 4.2 Região quadrada em Q8, E3M3, E2M2 e outros RN

**[VALIDADO — resolução dos codecs]** A amplitude estática do Fletcher é 8. Os formatos em software usam a maior potência de dois que leva essa amplitude para dentro da faixa finita. Isso evita parte dos estouros da fonte, mas pode desperdiçar quase toda a resolução na onda distante.

| Campo/codec | Escala de codificação | Primeiro valor físico positivo | Limiar RN entre zero e esse valor |
|---|---:|---:|---:|
| E4M3 escalado | 32 | 0,0000610352 | 0,0000305176 |
| E5M2 escalado | 4.096 | 3,72529×10⁻⁹ | 1,86265×10⁻⁹ |
| E3M3 escalado | 2 | 0,015625 | 0,0078125 |
| E2M3 escalado | 0,5 | 0,25 | 0,125 |
| E3M2 escalado | 2 | 0,03125 | 0,015625 |
| E2M2 escalado | 0,5 | 0,5 | 0,25 |
| E3M1 escalado | 2 | 0,0625 | 0,03125 |
| E2M1 escalado | 0,5 | 1 | 0,5 |
| Q16 | 32.767/8 | 0,000244148 | 0,000122074 |
| Q8 | 127/8 | 0,0629921 | 0,0314961 |
| Q6 | 31/8 | 0,258065 | 0,129032 |

Esses limiares são de valores de campo perto de zero, não estimativas do erro total. A evolução quantiza repetidamente fonte, estados e resultados. Quando o pequeno valor gerado no vizinho arredonda para zero, o sinal não atravessa aquela ligação naquele passo. A região ativa fica presa às direções e alcance do stencil e pode assumir forma aproximadamente quadrada. É um comportamento de propagação da **recorrência quantizada**, não evidência suficiente de um stencil trocado.

No Q8, o limiar RN 0,0315 excede a amplitude da onda final FP64. No E3M3, mesmo o menor valor positivo é maior que essa amplitude. E2M1 elimina o sinal no plano nos instantes analisados. O branco no campo zero, acompanhado do anel no mapa de erro, significa que **a onda de referência está ausente do candidato**; não significa que a diferença desenhou uma nova onda no candidato.

**Diagnóstico:** limitação de faixa/resolução da parametrização atual demonstrada; não foi encontrado um erro comum de endereçamento que explique todos esses modos. A adequação da escala global é um problema de projeto numérico. Aumentar sua folga para evitar saturação piora a resolução; reduzir a amplitude global pode saturar a fonte, como já aconteceu no histórico Q32. Não existe um único ajuste global que resolva ambos sem testar a faixa dinâmica espacial.

**[PROPOSTA]** Escala por bloco, tratamento da região da fonte com outro expoente, estado em componentes, reformulação por incrementos com representação explícita ou precisão adaptativa são alternativas. Devem armazenar sua escala/metadados e preservar as condições de contorno. Uma escala variável exige converter **os dois níveis temporais p/q**, os halos e a fonte de maneira consistente; não se pode mudar o expoente de um buffer sem atualizar sua interpretação.

### 4.3 Ruído espalhado e saturação com SR

Entre dois valores representáveis separados por Δ, para um valor a distância δ do inferior, o SR ideal escolhe o superior com probabilidade δ/Δ. Sua variância local é `δ(Δ−δ)`, limitada por `Δ²/4`. Média local sem viés **não implica estabilidade da trajetória**, nem baixa variância depois de 500 atualizações.

Um modelo útil é `e[n+1]=G e[n]+η[n]`. Erros de arredondamento são propagados pelo operador G. No leapfrog, a resposta depende do modo, da fase e do horizonte; não se deve assumir que o erro sempre cresce como raiz quadrada do número de passos. A quantização, as correlações do hash e a saturação tornam esse modelo apenas uma aproximação analítica.

No Fletcher, Q6/Q5/Q4+SR e FP6/FP5/FP4+SR apresentam ruído dominante. Uma frente que se expande por dependências numéricas pode alcançar regiões fora da frente física visível: o cone de dependência do stencil tem alcance de até quatro células por eixo e passo, maior que o avanço físico. Isso não prova acesso indevido à memória. A saturação é uma não linearidade adicional e elimina a propriedade de média sem viés, mesmo com um sorteador perfeito.

**[VALIDADO — caso observado]** Em 0,5 s, Q6+SR tem máximo absoluto 8 e erro L2 do plano de aproximadamente 1.039,3; a semelhança cosseno com a referência é apenas 0,00184. BF16+SR de armazenamento mantém a estrutura, mas seu erro de plano é maior que BF16s com RN neste caso. Portanto, **SR não é uma melhoria universal**.

**[PROPOSTA]** Medir conjuntos de sementes de arredondamento independentes, viés por voxel/região, variância, saturação por passo e espectro do erro. As 20 repetições atuais de tempo reproduzem o mesmo sorteio determinístico; não são 20 trajetórias SR independentes. Uma chave de seed SR precisa ser um fator separado da seed da entrada.

### 4.4 Codecs: defeito de SR, casos RN e limites do diagnóstico

Em `src/common/lowbit_float.hpp:91–99`, a codificação termina com zero quando o deslocamento exigido é maior que 31. Isso é adequado para RN de valores suficientemente menores que meia unidade mínima, mas é incorreto para SR enquanto houver probabilidade representável de arredondar para cima.

**Contraexemplo concreto:** E2M1 tem unidade mínima codificada 0,5. Para `y=0,5/1024=0,00048828125`, o resultado correto do SR é 0,5 com probabilidade 1/1024, inclusive quando o sorteio inteiro é zero. O algoritmo devolve zero antes de usar o sorteio. O mesmo mecanismo foi demonstrado por análise de bits e reproduzido em um pequeno executável host que inclui diretamente o header original, sem modificar seus fontes, nos oito layouts E4M3, E5M2, E3M3, E2M3, E3M2, E2M2, E3M1 e E2M1. A eliminação antecipada de subnormais FP32 também contraria o SR de subnormais BF16 representáveis; não é relevante para as amplitudes macroscópicas desta campanha, mas pertence ao contrato do conversor.

**[PROPOSTA — correção]** Separar o caminho RN do caminho SR. No regime subnormal, construir a probabilidade `|y|/unidade_mínima` com bits de significando/expoente e comparar com um limiar inteiro de 32 ou 64 bits, evitando shifts inválidos. Definir explicitamente a menor probabilidade resolvida pelo RNG; se ela for menor que 2⁻³², não prometer SR real exato com apenas um sorteio de 32 bits. Preservar sinal de zero e definir a política para infinitos, NaN e saturação.

Foram confrontados **1.644 casos positivos de RN** com níveis exatos e pontos imediatamente abaixo/acima dos meios de intervalos dos oito layouts; não apareceram divergências. Essa verificação no host não prova todos os padrões FP32, a execução CUDA nem o SR. Ela restringe o diagnóstico: não há evidência de que todo o codec RN esteja quebrado, enquanto o contraexemplo SR é inequívoco.

### 4.5 FP8, modelo BF16 e DW32

E4M3 sem escala tem unidade mínima 0,001953125, muito maior que E4M3 escalado. O ajuste de escala melhora o alcance dos sinais pequenos, mas não aumenta os três bits de fração dos valores normais. E5M2 dispõe de mais alcance de expoente e só dois bits de fração; sua grande amplitude de ruído mostra por que maior faixa não implica maior fidelidade.

As variantes `fp32mbf16`, `fp16smbf16` e `bf16smbf16` alteram os dez coeficientes armazenados do meio. O modelo BF16 pode mudar velocidades, direções efetivas e fase. A preservação da frente e erros moderados desses modos não demonstram que o modelo foi armazenado incorretamente. A ablação do meio é necessária para separar erro do campo de erro dos parâmetros.

DW32 usa pares FP32, TwoSum e produto com FMA de resíduo, exigindo `-fmad=false` para impedir contrações que invalidam a decomposição. O histórico já documenta uma correção desse problema. No caso atual seu erro é da ordem de 10⁻¹³ e o tempo total é cerca de 1,56× melhor que FP64. **Não é IEEE binary64 geral:** dois significandos FP32 fornecem aproximadamente 48 bits significativos e a faixa de expoentes continua limitada pelo FP32; binary64 tem 53 bits e outra faixa. A interpretação correta é aproximação de alta precisão por pares, validada neste domínio. Não renomear desempenho observado como execução em Tensor Cores.

## 5. HotSpot3D: análise das 42 estratégias

### 5.1 Operador, contornos e forma incremental

O operador absoluto de `src/hotspot3d/hotspot3d_kernel.cuh:21` combina sete temperaturas, potência e ambiente:

\[
T'=c_cT+\sum_{v\in\{W,E,S,N,B,A\}}c_vT_v+sP+c_tT_{amb},
\quad c_c=1-(2c_e+2c_n+3c_t).
\]

As faces reutilizam a própria célula para fluxo nulo. O estado final vem do ponteiro corrente depois das trocas, evitando o erro n−1 do Rodinia original que já foi corrigido no projeto. A forma `delta` calcula a mesma discretização em aritmética real por diferenças para o centro, incluindo `c_t(Tamb−T)` e `sP`; sua ordem de arredondamento é diferente.

Com pesos não negativos e `cc≥0`, a faixa entre a entrada e os equilíbrios `Tamb+sP/ct` é invariante para o mapa exato. A prova precisa ser refeita ou limitada quando os pesos são quantizados, ocorrem saturações ou a atualização usa uma ordem com arredondamentos relevantes. A aceitação de `--allow-unstable` também muda essa premissa.

### 5.2 Escala FP8 absoluta: falha de cobertura da trajetória

`src/hotspot3d/hotspot3d_main.cu:580–584` cria a escala absoluta FP8 somente a partir dos limites iniciais. Em contraste, o ramo delta nas linhas 589–600 inclui o equilíbrio térmico. Para o caso 248³, os próprios `result.json` registram:

| Estratégia | Offset T | Escala T | Faixa finita física | Estado final |
|---|---:|---:|---|---|
| FP8 E4M3s | 330 | 8 | [274; 386] K | todas as 15.252.992 células em 274 K; saturação registrada em todas |
| FP8 E5M2s | 330 | 1.024 | [274; 386] K | todas as células em 298 K; contador final de saturação zero |
| FP64 | — | — | referência | [81,086273; 83,803942] K |

O resfriamento real atravessa o limite inferior. No E4M3, o campo é recortado nesse limite. **Isso é um erro de projeto da escala para o workload**, não uma consequência inevitável do nome FP8. Usar apenas a faixa inicial não satisfaz a pré-condição do armazenamento durante a simulação.

O E5M2 demonstra outro mecanismo simultâneo. Para um campo uniforme em 298 K e potência 0,5, o mapa sem quantização dá aproximadamente **294,4358 K**. Os vizinhos do codec abaixo de 298 incluem 290 K; o meio é 294 K. RN volta a 298 K e o resfriamento estagna antes da saturação. Um contador final de saturação zero não prova que o método preservou a dinâmica.

**[PROPOSTA — correção]** Derivar a faixa de uma região invariante que inclua entrada, ambiente e fonte, com validação dos pesos após quantização; ou adotar escala por bloco/tempo com protocolo de reescala auditável. Registrar saturações **antes** do recorte e por passo, não apenas valores finais coincidentes com o código extremo. Corrigir a faixa não resolve sozinho a estagnação: a resolução por passo e a ordem de atualização continuam relevantes.

### 5.3 BF16/FP16: pontos fixos artificiais e perda de incrementos

O BF16 uniforme termina em 213 K; `bf16a32` termina em 100,5 K. Não há NaN, mas ambos estão longe da referência. Um teste de campo uniforme torna o mecanismo visível: usando os coeficientes BF16 registrados e a ordem de operações do kernel, a atualização de **T=213 K, P=0,5** produz as somas `196, 198, 200, 202, 204, 208, 212, 212, 213`. Ou seja, 213 é um ponto fixo artificial desse mapa arredondado para esse exemplo.

Acumular em FP32 reduz parte da perda, mas cada produto em C ainda é arredondado para BF16/FP16 antes de entrar em A. Portanto, `bf16a32` não é equivalente a Tensor Core BF16×BF16→FP32, que acumula produtos com outra semântica. Trocar somente A não restaura bits perdidos nos produtos e no estado.

Os modos `fp16s/bf16s`, embora calculem em FP32, ainda quantizam o resultado a cada passo. O delta RN conserva diferenças de maneira mais favorável, mas `vm+delta` também pode voltar ao mesmo valor armazenado. A melhoria do delta não deve ser descrita como eliminação geral da estagnação. SR reduz esse viés em vários modos do HotSpot3D, com variância e caudas de erro que continuam muito acima da tolerância de 0,001 K nos formatos menores. Os formatos FP por faixa podem ainda ter níveis adjacentes fora do intervalo físico invariante: FP4+SR chega a 18 K no caso observado. A prova do mapa real não é automaticamente preservada pela quantização; é preciso testar o fechamento da faixa sob o quantizador, além da cobertura do armazenamento.

### 5.4 Resultados completos e adequação

Na tabela, os erros são do **estado completo** no caso 248³, 2.622 passos; há uma execução com comparação numérica por estratégia nessa malha, separada das vinte repetições de tempo. O estado final ilustrativo vem da sessão de variabilidade. **OK** significa somente que o erro máximo dessa tabela atende a 0,001 K; não aprova todos os domínios. **Qnt** indica erro associado a quantização/estagnação; **SR** indica redução de viés com ruído; **Faixa** indica a falha de cobertura demonstrada.

| ID | S / C / A | Erro L2 | Erro máximo (K) | Leitura do caso |
|---|---|---:|---:|---|
| `bf16` | bf16 / bf16 / bf16 | 1.584 | 131.9 | Qnt; fora da tolerância |
| `bf16a32` | bf16 / bf16 / fp32 | 0.2194 | 19.41 | Qnt; fora da tolerância |
| `bf16d` | bf16 / fp32 / fp32 | 0.1704 | 14.67 | Qnt; fora da tolerância |
| `bf16dsr` | bf16 / fp32 / fp32 | 0.003026 | 1.484 | SR; fora da tolerância |
| `bf16s` | bf16 / fp32 / fp32 | 0.1704 | 14.67 | Qnt; fora da tolerância |
| `fp16` | fp16 / fp16 / fp16 | 0.04246 | 4.583 | Qnt; fora da tolerância |
| `fp16a32` | fp16 / fp16 / fp32 | 0.03198 | 3.622 | Qnt; fora da tolerância |
| `fp16d` | fp16 / fp32 / fp32 | 0.02129 | 1.837 | Qnt; fora da tolerância |
| `fp16dsr` | fp16 / fp32 / fp32 | 0.0004007 | 0.1896 | SR; fora da tolerância |
| `fp16s` | fp16 / fp32 / fp32 | 0.0213 | 1.837 | Qnt; fora da tolerância |
| `fp32` | fp32 / fp32 / fp32 | 5.664e−6 | 0.000975 | OK |
| `fp32d` | fp32 / fp32 / fp32 | 2.598e−6 | 0.000224 | OK |
| `fp32dsr` | fp32 / fp32 / fp32 | 4.078e−8 | 1.265e−5 | OK |
| `fp4e2m1d` | fp4-e2m1 / fp32 / fp32 | 3.064 | 256.9 | Qnt; fora da tolerância |
| `fp4e2m1dsr` | fp4-e2m1 / fp32 / fp32 | 0.07945 | 65.52 | SR; fora da tolerância |
| `fp5e2m2d` | fp5-e2m2 / fp32 / fp32 | 3.005 | 256.9 | Qnt; fora da tolerância |
| `fp5e2m2dsr` | fp5-e2m2 / fp32 / fp32 | 0.05178 | 33.59 | SR; fora da tolerância |
| `fp5e3m1d` | fp5-e3m1 / fp32 / fp32 | 3.064 | 256.9 | Qnt; fora da tolerância |
| `fp5e3m1dsr` | fp5-e3m1 / fp32 / fp32 | 0.0793 | 65.52 | SR; fora da tolerância |
| `fp64` | fp64 / fp64 / fp64 | 0 | 0 | OK |
| `fp6e2m3d` | fp6-e2m3 / fp32 / fp32 | 2.81 | 232.9 | Qnt; fora da tolerância |
| `fp6e2m3dsr` | fp6-e2m3 / fp32 / fp32 | 0.03259 | 17.44 | SR; fora da tolerância |
| `fp6e3m2d` | fp6-e3m2 / fp32 / fp32 | 3.005 | 256.9 | Qnt; fora da tolerância |
| `fp6e3m2dsr` | fp6-e3m2 / fp32 / fp32 | 0.05179 | 33.59 | SR; fora da tolerância |
| `fp7e3m3d` | fp7-e3m3 / fp32 / fp32 | 2.81 | 232.9 | Qnt; fora da tolerância |
| `fp7e3m3dsr` | fp7-e3m3 / fp32 / fp32 | 0.03259 | 17.44 | SR; fora da tolerância |
| `fp8e4m3d` | fp8-e4m3 / fp32 / fp32 | 2.81 | 232.9 | Qnt; fora da tolerância |
| `fp8e4m3dsr` | fp8-e4m3 / fp32 / fp32 | 0.03259 | 17.44 | SR; fora da tolerância |
| `fp8e4m3s` | fp8-e4m3 / fp32 / fp32 | 2.324 | 192.9 | Faixa + quantização |
| `fp8e5m2d` | fp8-e5m2 / fp32 / fp32 | 3.005 | 256.9 | Qnt; fora da tolerância |
| `fp8e5m2dsr` | fp8-e5m2 / fp32 / fp32 | 0.05179 | 33.59 | SR; fora da tolerância |
| `fp8e5m2s` | fp8-e5m2 / fp32 / fp32 | 2.616 | 216.9 | Faixa + quantização |
| `oz64` | fp64 / Ozaki-FP32 / int64 | 2.047e-15 | 9.237e-13 | OK |
| `q12dsr` | q12 / fp32 / fp32 | 0.0003391 | 0.1063 | SR; fora da tolerância |
| `q16d` | q16 / fp32 / fp32 | 0.001352 | 0.1165 | Qnt; fora da tolerância |
| `q16dsr` | q16 / fp32 / fp32 | 2.12e−5 | 0.006227 | SR; fora da tolerância |
| `q32d` | q32 / fp32 / fp32 | 1.982e−8 | 1.847e−6 | OK |
| `q4dsr` | q4 / fp32 / fp32 | 0.07283 | 16.08 | SR; fora da tolerância |
| `q5dsr` | q5 / fp32 / fp32 | 0.04591 | 7.161 | SR; fora da tolerância |
| `q6dsr` | q6 / fp32 / fp32 | 0.02426 | 6.272 | SR; fora da tolerância |
| `q8d` | q8 / fp32 / fp32 | 0.3473 | 30.02 | Qnt; fora da tolerância |
| `q8dsr` | q8 / fp32 / fp32 | 0.0054 | 1.715 | SR; fora da tolerância |

No caso de 248³, FP32 está perto do limite de aplicação; FP32d, FP32d+SR, Q32d e oz64 têm erros menores. Não se deve generalizar esse resultado para os demais workloads. O FP32 de 512²×8 e 20.000 passos apresenta deriva diferente; a geometria altera coeficientes, duração e equilíbrio.

![Erros máximos das 41 estratégias candidatas do HotSpot3D, contra FP64. A linha marca o critério de aplicação; maior velocidade não compensa ultrapassá-lo.](figuras/hotspot_erro_maximo_42.png)

### 5.5 Q32d: limitação de domínio da diferença inteira

`FixedCodec::diff`, em `src/hotspot3d/hotspot3d_codec.cuh:127–130`, subtrai códigos como uint32 e converte o resultado para int32. Para B≤31, a diferença cabe no intervalo assinado sob o domínio declarado. Para B=32, há pares válidos que não cabem: `a=0xffffffff`, `m=0` tem diferença matemática **4.294.967.295**, mas o caminho de complemento de dois dos alvos usados produz **−1**.

**[VALIDADO — contraexemplo de domínio]** O codec Q32 não é correto para toda a faixa de códigos anunciada. **[PENDENTE — ocorrência nas campanhas]** Isso não explica automaticamente o erro observado: na entrada sintética 248³, a variação inicial de 20 K ocupa apenas uma fração da faixa de aproximadamente 260 K; os resultados Q32d atuais são muito bons. A ativação desse problema requer diferenças grandes entre vizinhos, possíveis em entradas/condições mais gerais aceitas pelo programa.

**[PROPOSTA]** Especializar Q32 com subtração assinada em int64 antes da conversão ou estabelecer e verificar um limite matemático de diferença. Int64→FP32 ainda perde bits em diferenças grandes, por isso a estratégia deve declarar seu contrato computacional. O teste independente precisa cobrir extremos e sinais; comparar CPU e GPU usando o mesmo codec não detecta o erro compartilhado.

### 5.6 Oz64: resultado forte, domínio restrito e ausência de Tensor Core

O código atual divide valores positivos em seis fatias de dez bits, calcula produtos escalares parciais em FP32 e acumula em inteiros de 64 bits. Para oito termos, produtos de fatias de dez bits e sua soma parcial cabem na exatidão do significando FP32 sob os limites do algoritmo. O `minifloat_check` existente contém uma comparação parcial com `__int128`; a referência CPU de atualização, entretanto, compartilha `ozaki_update` com a GPU.

Os dados de 248³ mostram erro máximo de aproximadamente **9,24×10⁻¹³ K**, mas tempo total **1,1249 s**, contra **1,0589 s** do FP64. Logo, a emulação atual é numericamente forte neste caso e **não acelerou** esse workload.

Seu domínio não é toda aritmética IEEE FP64: `ozaki_fixed` ignora sinal, zera subnormais e depende de limites de expoente/valor; os comentários assumem temperaturas positivas abaixo de 2¹⁰ e pesos adequados. Sem checagens suficientes, entradas negativas ou fora da faixa podem ser aceitas e calculadas incorretamente. A generalização para Fletcher, com campos assinados e cancelamento forte, exige outra implementação; copiar o codec seria incorreto.

**[PROPOSTA]** Validar explicitamente o domínio ou fornecer um algoritmo assinado e com escala controlada. Separar garantia de soma parcial exata, truncamento de pares omitidos, reconstrução e arredondamento final. Uma aproximação precisa neste domínio não é prova de reprodução de toda operação binary64 nem de corretude arredondada para qualquer entrada.

### 5.7 Fatores que confundem comparações de precisão

O caminho delta/codec calcula parâmetros do host em double; vários caminhos absolutos calculam em float. Assim, Q32d versus FP32 altera **representação, ordem de atualização e precisão dos coeficientes**. O menor erro de Q32d não pode ser atribuído isoladamente a ponto fixo. Um novo desenho deve incluir controles com os mesmos coeficientes, entrada e arredondamento, variando um fator explicitamente ou usando um fatorial que permita separar os efeitos.

## 6. O que significa computar na precisão da estratégia

### 6.1 Contrato recomendado

Cada estratégia deve declarar separadamente: formato lógico do estado; contêiner e bits físicos; formato dos operandos; precisão do produto; acumulação; coeficientes/modelo; conversões; arredondamento e saturação; escalas; backend; instruções esperadas; requisitos de arquitetura; workspace; e pontos em que o estado é quantizado. Emulação precisa distinguir **precisão lógica** de **aritmética física usada para simulá-la**.

As classes existentes são:

| Classe | Exemplos | Interpretação correta |
|---|---|---|
| Uniforme convencional | Fletcher BF16; HotSpot FP16/BF16; FP32/FP64 | Operações e estados na precisão indicada, respeitadas conversões auxiliares |
| Produto reduzido, soma ampliada | HotSpot `fp16a32`, `bf16a32` | Precisão mista explícita; produto já arredondado em C |
| Estado reduzido, cálculo FP32 | Fletcher `s`, `z`, Q; HotSpot `s`, codecs `d/dsr` | Compressão/quantização de estado; não aritmética integral FP8/Q |
| Modelo reduzido | Fletcher `*mbf16` | Fator de precisão do modelo, separado do campo e cálculo |
| Emulação por componentes | Fletcher DW32; HotSpot oz64 | Precisão superior aproximada por operações menores; não Tensor Core no código atual |

A lista exata por identificador, S/C/A e kernel está nos dossiês em `contexto/` e no CSV `dados/estrategias_248.csv`. FP4–FP7 atuais ocupam **um byte por elemento**, e não quatro a sete bits físicos; não há empacotamento subbyte nesses arrays.

No SM 8.6/8.9, não se deve concluir que BF16 escalar inexiste porque `add.bf16` exige SM90: os headers CUDA 12.9 inspecionados implementam soma/subtração/produto BF16 nesses alvos por `fma.rn.bf16` com 1, −1 ou zero. Isso preserva o arredondamento BF16 e não transforma a política uniforme em armazenamento apenas. A inspeção de PTX/SASS do artefato efetivamente medido continua sendo a evidência de instruções finais.

### 6.2 Como atender ao requisito do usuário

**[PROPOSTA]** Manter o catálogo histórico como controles de armazenamento, com rótulos explícitos, e criar famílias computacionais distintas. Não redefinir silenciosamente `q8`, `bf16` ou `fp8e4m3z` e comparar seus novos resultados com o histórico sob o mesmo identificador.

Para um caminho Tensor Core, o nome deve dizer, por exemplo, **“estado FP16; operandos FP16; produto tensorial; acumulação FP32; atualização FP32; quantização por passo”**. Isso é computação mista real com operandos reduzidos. **Não satisfaz uma exigência de todas as operações e acumulações em FP16**, e não deve ser vendido assim. Se o experimento exigir aritmética lógica uniforme FP8, será necessário emular cada operação e arredondá-la, ou usar instruções específicas disponíveis no alvo; o atual laço FP32 seguido de uma única quantização de armazenamento não é essa emulação.

TF32 também merece rótulo preciso: seus operandos residem em contêineres de 32 bits; usar MMA TF32 não reduz a memória do estado para 19 bits. Se o estado deve ter precisão lógica TF32, precisa ser quantizado explicitamente nas fronteiras temporais. Se o objetivo é emular FP32 por componentes TF32, o estado FP32 é coerente com a precisão lógica superior, mas as operações de componentes e o custo adicional devem ser declarados.

## 7. Achados e especificações de correção

Esta seção especifica mudanças futuras. **Nenhuma foi aplicada ao código nesta etapa.**

| ID / prioridade | Evidência e diagnóstico | Implementação proposta | Aceitação necessária |
|---|---|---|---|
| F01 / imediata | Derivada BF16 de constante positiva; operador perde consistência | Nova variante por diferenças, modelo/cálculo desacoplados; ablação do operador | Constante e modos longos; estabilidade do TTI; onda completa e erro versus FP64 |
| H01 / imediata | FP8 absoluto HotSpot não cobre a trajetória; E4M3 satura em 274 K | Faixa invariante ou protocolo de reescala; contador pré-recorte | Trajetória de resfriamento/aquecimento; nenhuma saturação não prevista; erro máximo |
| C01 / imediata | SR zera probabilidades representáveis quando `shift>31` | Tratamento subnormal probabilístico sem shifts inválidos; política de RNG definida | Oráculo independente para probabilidades, sinais e extremos; testes host/device |
| H02 / alta | Q32d usa diferença int32 para códigos de 32 bits | Diferença int64 especializada ou precondição verificada | Pares extremos; entrada em degrau; CPU independente e CUDA |
| H03 / alta | Oz64 tem domínio positivo/faixa restrita sem garantia geral | Validação de domínio; implementação assinada se necessária | Limites, sinais, subnormais, pesos, overflow e reconstrução |
| M01 / alta | Nomes/metadados não identificam toda a execução | Contrato S, operandos, produto, A, modelo e backend; precisão lógica versus física | Manifesto gerado do dispatch real e inspeção do binário |
| V01 / alta | Testes de execução/determinismo aprovam modos sem fidelidade | Critérios separados para codec, operador, trajetória e aplicação | Testes independentes e resultados de todos os modos, inclusive rejeitados |
| F02 / investigação | Fonte usa conversão determinística mesmo em políticas SR | Declarar essa escolha ou criar política SR da fonte com chave independente | Preservação do impulso/injeção; comparação da mesma fonte física |
| R01 / robustez | Bordas, espaçamentos e RNG de absorção têm premissas pouco explícitas | Validar `bord≥4`, absorvedor e espaçamentos; registrar seed/modelo | Recusa clara de configurações inválidas; mesmos hashes do modelo entre modos |

F01 é um **defeito de consistência numérica da formulação de baixa precisão**, não evidência de memória corrompida. H01 e C01 são falhas demonstradas de projeto/implementação. H02/H03 são defeitos de domínio com contraexemplos; sua ocorrência nas execuções atuais não foi demonstrada. A classificação evita tanto declarar tudo “bug” quanto naturalizar qualquer divergência como baixa precisão.

## 8. Estado da arte: evidência utilizável e limites

### 8.1 Stencils sobre unidades matriciais

**ConvStencil, PPoPP 2024**, transforma stencils por `stencil2row`, tesselação e fusão, com otimizações de layout e memória compartilhada. Em A100 80 GB, reporta em média **2,02× sobre DRStencil**. Seu caminho FP64 usa características de A100; a comparação com TCStencil FP16 inclui uma normalização estimada por fator quatro. Portanto, o artigo sustenta a transformação e as técnicas, mas não prova aceleração do Fletcher TTI nem uma comparação de mesma precisão na 4090. [Artigo primário](https://www.microsoft.com/en-us/research/wp-content/uploads/2024/04/ppopp24_ConvStencil.pdf).

**SPIDER, PPoPP 2026**, usa permutações de linhas/colunas para adequar zeros estruturais à esparsidade 2:4 sem remover contribuições matemáticas. Avalia stencils 1D/2D em A100 e reporta médias de 4,71× sobre DRStencil e 1,88× sobre ConvStencil. A avaliação normaliza baselines de precisões diferentes por um fator estimado. É evidência para estudar esparsidade exata do operador, não autorização para descartar pesos pequenos ou assumir os mesmos ganhos em um TTI 3D acoplado. [Artigo, versão de dezembro de 2025](https://arxiv.org/html/2506.22035v3).

**Do We Need Tensor Cores for Stencil Computations?, preprint de 2026**, apresenta um modelo de redundância, memória e fusão temporal, validado com implementações em A100. Seu resultado útil é a existência de uma região de vantagem condicionada ao custo efetivo: stencil pode migrar de memória para computação após fusão, e o trabalho matricial extra pode neutralizar o pico tensorial. É a justificativa para medir tráfego e inflação, não só FLOPS. [Preprint](https://arxiv.org/html/2603.00477v1).

**PrismStencil, preprint de outubro de 2026**, usa mapeamentos multidimensionais gather/scatter e reutilização entre produtos. Em A100 SXM, reporta **2,13× sobre LoRAStencil em FP64** e **2,17× sobre SPIDER em TF32**. Os autores estimam baselines FP16 para TF32, usam tamanhos ligeiramente diferentes por implementação e reportam o pico entre dez medições. Os ganhos são menores para stencils estrela, inclusive 3D de sete pontos. A técnica merece reprodução, mas esses números não têm o mesmo protocolo do projeto nem comprovam fidelidade ao FP32. [Preprint](https://arxiv.org/html/2610.18382v1).

**FlashFFTStencil, PPoPP 2025**, usa FFT para transformar o problema em operações densas e explorar fusão temporal, evitando parte da esparsidade da matricização direta. O artigo reporta média de 2,57× sobre sua referência de estado da arte. Para este projeto, a aplicabilidade depende de operador, fonte, halos e contornos: não se pode aplicar diagonalização global constante ao TTI com coeficientes espaciais e absorvedor sem uma demonstração de equivalência. [Artigo primário](https://www.likun.tech/pdf/ppopp25_FlashFFTStencil.pdf).

**Le Fèvre e Ltaief, EAGE 2024**, estudam kernels PDE em A100 com GEMV/GEMM e precisões reduzidas. O resumo técnico deixa a extensão para a equação de onda e condições de contorno como trabalho posterior. É uma referência próxima da motivação do usuário, mas não uma implementação já validada de Fletcher. A apresentação específica mencionada pelo usuário não pôde ser identificada de forma inequívoca só pela descrição. [Resumo técnico](https://www.earthdoc.org/content/papers/10.3997/2214-4609.2024636014?crawler=true&mimetype=application/pdf).

### 8.2 Precisão reduzida em propagação de ondas

**Fabien-Ouellet, Geophysics 2020**, demonstra que escalar a expressão de diferenças finitas permite computação FP16 de propagação elástica isotrópica, com desempenho próximo de duas vezes o FP32 no hardware avaliado e redução de memória. A evidência é particularmente relevante porque supera limites de faixa por reformulação do cálculo, não apenas do armazenamento. A física e os critérios de aplicação diferem do TTI deste repositório; o resultado sustenta uma variante FP16 adimensionalizada a validar, não sua aprovação antecipada. [Artigo do autor](https://gfabieno.github.io/bib/2020_geophysics_fp16.pdf).

O levantamento de SR de **Croci, Fasi, Higham, Mary e Mikaitis, 2022** trata viés, implementação e análise probabilística. Ele não implica que qualquer hash ou truncamento seja SR correto, nem que SR estabilize uma PDE cujo operador já foi alterado. A referência citada em comentários locais como “Croci e Giles” deve ser corrigida bibliograficamente quando o código/documentação forem revisados: o survey usado aqui tem aqueles cinco autores. [Publicação e DOI](https://durham-repository.worktribe.com/output/1212255/stochastic-rounding-implementation-error-analysis-and-applications).

### 8.3 Emulação FP32 e FP64

**Henry, Tang e Heinecke, ARITH 2019**, fundamentam decomposição de FP32 em componentes BF16 e recomposição de produtos. Os ganhos discutidos dependem do balanço entre unidades, número de produtos e acumulação; decompor um operando não garante um resultado FP32 por si só. [Artigo](https://arxiv.org/abs/1904.06376).

**Ootomo e Yokota, 2022, versão revisada 2023**, mostram que resíduos FP16 por si só não recuperam toda a precisão FP32: arredondamento interno e underflow dos termos de correção importam. Seu GEMM em A100 reporta **51 TFLOP/s com FP16 em faixa limitada** e **33 TFLOP/s com TF32 em faixa completa de expoentes FP32**, frente ao pico FP32 de 19,5 TFLOP/s. São resultados de matrizes densas e de um algoritmo específico; não garantem equivalência bit a bit de cada FMA do stencil. [Artigo](https://arxiv.org/html/2203.03341v3).

**Ozaki com unidades inteiras**, investigado por Ootomo, Ozaki e Yokota, divide operandos para obter produtos/somas parciais exatos em acumuladores inteiros. O custo varia com bits por fatia, comprimento da redução e quantidade de pares. É diferente do oz64 escalar atual, que usa produtos FP32. [DGEMM on Integer Matrix Multiplication Unit](https://arxiv.org/html/2306.11975v4).

**Ozaki Scheme II, Ozaki/Uchino/Imamura**, usa resíduos e o Teorema Chinês dos Restos. Na RTX 4090, o artigo reporta, para matrizes 2.048³/4.096³/8.192³, DGEMM cuBLAS de cerca de **0,61/0,62/0,62 TFLOP/s** e uma configuração `fast-14` de **3,73/6,94/9,81 TFLOP/s**. Isso é evidência experimental direta na arquitetura de interesse para emulação FP64 por INT8 Tensor Cores. Ainda é GEMM grande: um tile de stencil com K pequeno, fonte e conversões por passo tem outro custo. Precisão depende da seleção de módulos e da estimativa de magnitude; uma configuração rápida não deve ser adotada sem análise de erro. [Artigo, v4 de setembro de 2026](https://arxiv.org/html/2504.08009).

Duas extensões recentes exigem qualificação. O preprint **FP4 Base-13, agosto de 2026**, representa inteiros por componentes E2M1 e demonstra GEMM FP64 emulado em **RTX PRO 6000 Blackwell**, competitivo com FP8 e superior em um problema 16.384³. Não fornece um caminho FP4 nativo para Ada. [Artigo](https://arxiv.org/abs/2608.06812). **Ozaki 2.5, setembro de 2026**, discute formação de planos de resíduos, pipeline e gargalos de conversão, mas declara que seus resultados são **projeções de modelo pendentes de medição**. Seus números não foram tratados como benchmarks medidos. [Preprint](https://arxiv.org/abs/2609.09095).

### 8.4 Formatos por bloco e suporte atual das bibliotecas

A especificação **OCP MX 1.0** define formatos com escala compartilhada, incluindo MXFP8, MXFP6, MXFP4 e MXINT8. Blocos de 32 elementos compartilham escala E8M0. Isso altera a representação e o contrato de produto/escalas; não é equivalente a aplicar a mesma escala global do Fletcher a todo o domínio. A especificação não escolhe automaticamente o algoritmo de escala adequado à PDE. [Especificação primária](https://www.opencompute.org/documents/ocp-microscaling-formats-mx-v1-0-spec-final-pdf).

A documentação **cuBLAS 13.5**, consultada nesta investigação, informa **BF16x9 para FP32 em SM10.0/10.3, CUDA12.9+**, e **emulação FP64 por ponto fixo em SM8.x/9.0/10.x/11.0/12.x, CUDA13.0u2+**. Logo, não é correto afirmar hoje que toda emulação FP64 cuBLAS é exclusiva de Blackwell. O ambiente medido usa CUDA12.9; precisa de outro ambiente versionado para essa API. Seleção automática, fallback nativo, mantissa dinâmica/fixa e workspace precisam ser registrados. A biblioteca opera GEMM: ainda exige formular o stencil como problema matricial. [Documentação de emulação cuBLAS](https://docs.nvidia.com/cuda/cublas/index.html#floating-point-emulation).

## 9. Portfólio de estratégias computacionais propostas

As alternativas abaixo ampliam **mecanismos**, não somente nomes de formatos. Devem ser implementadas gradualmente depois dos diagnósticos prioritários. Todas são **[PROPOSTA]**, salvo os controles existentes explicitamente identificados.

### 9.1 FP16 uniforme adimensionalizado com SIMD

**Representação/operações.** Estado e coeficientes dimensionais transformados para valores seguros em FP16; produtos, somas e armazenamento FP16, com variantes de acumulação ampliada nomeadas separadamente. Combinar p/q em `half2` quando as operações forem independentes e desempacotar somente no acoplamento.

**Fletcher.** O impedimento atual é que `v²≈10⁷` excede 65.504. Pré-combinar fatores como `dt²v²/h²`, ou adimensionalizar tempo e espaço, mantém a mesma equação real com coeficientes menores. O tratamento de termos mistos deve incluir os dois espaçamentos corretos; não substituir tudo por um único h se a malha for anisotrópica. Derivadas por diferenças ajudam a preservar o modo constante. Fonte, modelo e dois níveis temporais precisam da mesma transformação inversível.

**HotSpot3D.** Representar anomalia relativa a uma temperatura de referência e atualizar diferenças, com escala que cubra fonte/ambiente. Não basta centrar o armazenamento e imediatamente reconstruir grandes temperaturas antes de todos os produtos. Uma formulação em anomalia deve operar diretamente nela.

**Potencial/limites.** SIMD e menor tráfego são ganhos plausíveis, não medidos aqui. FP16 tem mais bits de fração que BF16, porém faixa menor. Deve haver teste de underflow, overflow e estabilidade por horizonte. É uma alternativa convencional relevante mesmo que Tensor Cores não vençam.

### 9.2 BF16 com operador que preserve invariantes

**Representação/operações.** BF16 real nas operações e no estado, com somas por diferenças e coeficientes estruturados. A variante uniforme deve quantizar cada operação prevista; a variante produto BF16/acumulação FP32 tem outro identificador.

**Aplicação.** Prioridade para isolar F01. Uma formulação que mantém constante não garante boa dispersão nem tolerância: os sete bits de fração continuam escassos para cancelamento de alta ordem. É aceitável que a conclusão seja “estratégia inadequada para este horizonte”, depois de remover o defeito estrutural demonstrado.

### 9.3 Ponto fixo inteiro de verdade: Q15/Q23 e acumuladores largos

**Representação/operações.** Estado inteiro com escala potência de dois; coeficientes inteiros; multiplicação e soma inteiras; shifts com RN-even ou SR definido; int32/int64 para acumulação segundo limites provados. Evitar float dentro do produto do stencil. Nomear os operandos e a largura do acumulador, em vez de prometer “tudo Q16” quando a soma é Q31.

**Construção concreta para Fletcher.** Multiplicar os pesos da segunda derivada por 5.040 fornece `(-14350, 8064, -1008, 128, -9)`. A soma assinada é exatamente zero e a soma dos módulos com multiplicidade é **32.768**. Para estado assinado limitado a 32.767, o numerador 1D fica limitado por **1.073.709.056**, abaixo de int32 máximo. Isso prova um limite útil para **essa derivada**, não para o RHS completo. Os fatores do meio, o acoplamento, a fonte e a atualização temporal precisam de outros limites e escalas.

Para derivadas mistas, os pesos da primeira derivada podem ser inteiros sobre 840: `(672, −168, 32, −3)`. A composição direta pode exigir int64; não estender o limite int32 da derivada pura para todos os termos. Uma implementação separável pode reescalar o intermediário, com erro explicitamente analisado.

**HotSpot3D.** Pesos quantizados não negativos e fechamento da soma permitem manter monotonicidade quando o restante do contrato é atendido. Reservar o peso central pela soma dos outros pode preservar uma propriedade exata, mas é necessário garantir que ele permaneça não negativo. Potência e ambiente têm escalas próprias, convertidas por shifts/multiplicadores inteiros controlados.

**Potencial/limites.** Inteiros não são automaticamente mais rápidos que FP32 na 4090. Int64 e divisões podem ser caros. Pré-calcular reciprocais/shift com erro conhecido e evitar divisões por célula. A vantagem exige reutilização, SIMD ou Tensor Core, além da memória reduzida.

### 9.4 INT8 SIMD/DP4A com escala por bloco

**Representação/operações.** Quatro produtos int8 com acumulação int32 por DP4A, que usa o caminho inteiro SIMD, não Tensor Core. Estado e pesos quantizados por bloco, com alinhamento de escalas para vizinhos. Coeficientes que não cabem em int8 devem ser decompostos em componentes; simplesmente truncar os pesos racionais acima quebra o operador.

**Aplicação.** Mais simples que uma transformação matricial completa para reduções curtas. HotSpot3D tem sete pontos; Fletcher tem vários grupos de coeficientes. Padding, conversão e custo de reunir vizinhos podem dominar. Deve competir com o mesmo operador inteiro escalar e com `half2`; DP4A deve aparecer no binário e o erro de quantização precisa atender ao caso. [API SIMD NVIDIA](https://docs.nvidia.com/cuda/cuda-math-api/cuda_math_api/group__CUDA__MATH__INTRINSIC__SIMD.html).

### 9.5 Estado por blocos: BFP/MXFP8 e Tensor FP8

**Representação/operações.** Valores reduzidos e expoente compartilhado por bloco. Multiplicação tensorial de operandos FP8 em MMA na Ada; acumulação FP32 explícita. Escalas dos operandos entram no produto e devem ser aplicadas por termo/bloco no lugar correto. Blocos com a fonte não devem impor sua amplitude a regiões silenciosas distantes.

**Aplicação.** E4M3 é candidato inicial por ter mais fração que E5M2. A escolha deve considerar cancelamento e resolução do incremento, não apenas a amplitude máxima. Em Ada, implementar escalas em software não equivale a suporte nativo de MX com block scaling. Cada bloco armazenado precisa de metadados e protocolo de halo; quantização por bloco não pode depender da referência FP64 produzida depois da execução.

**Potencial/limites.** Reduz tráfego e melhora resolução local, mas traz reduções de máximos, sincronização e reescala. Estado de um byte com um expoente a cada 32 valores já supera oito bits por valor. Mudanças frequentes de escala podem reintroduzir erro temporal. Comparar escalas fixas, por passo e amortizadas, preservando o mesmo contrato de quantização.

### 9.6 FP32 emulado por produtos menores

**Representação/operações.** Decompor `x=x0+αx1+…` e calcular produtos cruzados em FP16/BF16/TF32, acumulando e recompondo em precisão suficiente. O produto dos termos principais sozinho não é emulação de FP32. Decidir quais termos podem ser descartados requer limite de erro relativo/absoluto e análise de cancelamento.

Para duas componentes, `(x0+αx1)(y0+αy1)` contém quatro termos; uma versão de três produtos descarta o termo residual×residual e precisa de justificativa. Com três componentes, nove produtos podem ser necessários em uma construção direta. A transformação do stencil multiplica esse custo pela inflação matricial.

**Ada.** Não priorizar BF16x9 manual como otimização de FP32: nove MMAs e conversões são incompatíveis com uma vantagem de pico BF16/FP32 de cerca de duas vezes. TF32 denso também não tem vantagem de pico sobre CUDA FP32 na 4090. Essas técnicas podem ser controles de precisão ou migrar para A100/Hopper/Blackwell, mas não devem ser vendidas como escolha performática da Ada sem medições que mudem esse balanço.

**Uso nos benchmarks.** O alvo é preservar o estado lógico FP32 usando operações reduzidas. No Fletcher, termos pequenos e cancelamento exigem correção bem escalada. No HotSpot, a soma temporal e o armazenamento podem dominar o erro, mesmo que o produto seja fiel. Validar GEMM isolado é necessário, porém insuficiente para a trajetória.

### 9.7 FP64 emulado por INT8 Tensor Cores: Ozaki I/II

**Representação/operações.** Estado lógico de alta precisão dividido em componentes ou resíduos; produtos int8 em MMA, acumulação int32 exata dentro de limites; reconstrução inteira/de precisão ampliada; arredondamento final definido. Coeficientes do stencil podem ter decomposição pré-calculada; o estado muda a cada passo e precisa de conversão/reutilização eficientes.

**Fletcher.** É o alvo de maior interesse para vencer FP64 na 4090, mas o método precisa tratar sinais e forte cancelamento. Derivadas podem ser tensorizadas por componentes; a recombinação TTI e o leapfrog também precisam manter a precisão alvo. Derivar tudo em alta precisão e reduzir o epílogo a FP32 limitará a fidelidade final. Um epílogo por pares FP32 é uma alternativa de aproximação de alta precisão, mas não prova a semântica binary64 completa.

**HotSpot3D.** O operador constante e a fonte fixa favorecem pré-processamento dos coeficientes e da potência. Os produtos têm K pequeno; a conversão por célula pode consumir o ganho. O oz64 escalar atual é o controle obrigatório: já demonstra boa fidelidade, mas não ganho no caso 248³.

**Exatidão inteira.** Para uma redução de comprimento K, garantir `K·amax·bmax < 2³¹` ou dividir a redução antes de overflow. Por exemplo, limites de int8 não são intercambiáveis com limites de fatias de dez bits FP32. A reconstrução CRT exige produto de módulos suficiente para o intervalo assinado estimado; falhar no limite pode produzir uma resposta finita completamente errada.

**Potencial.** Há benchmark denso real na 4090, ao contrário de várias alternativas. Ainda precisa demonstrar ganho **incluindo decomposição, halos, epílogo e reconstrução** no stencil. Uma chamada cuBLAS com fallback deve ser identificada; seu sucesso não prova que Tensor Cores executaram todo o trabalho.

### 9.8 Compensação temporal e estado em expansão

**Representação/operações.** Manter estado alto e resíduo baixo, ou um incremento temporal separado, somando com transformações sem erro quando suas precondições valerem. O resíduo pode usar FP16/FP32 ou componentes inteiras. É uma estratégia mista explícita e aumenta o armazenamento; não deve ser chamada de uniforme de oito bits.

**Aplicação.** No Fletcher, representar `v[n]=u[n]−u[n−1]` permite escrever `v[n+1]=v[n]+dt²R(u[n])`, `u[n+1]=u[n]+v[n+1]`. É uma identidade real do leapfrog, mas muda os pontos de arredondamento, a inicialização, a injeção de fonte e a representação dos estados. Requer nova variante e testes de equivalência. No HotSpot, uma compensação do incremento pode reduzir estagnação.

Não confundir isso com refinamento iterativo de sistemas lineares: o método de correção de um GEMM ou de uma solução linear não corrige automaticamente toda uma trajetória PDE. Recalcular um residual em alta precisão a cada passo também tem custo.

### 9.9 FP4/FP6 nativos, formatos emulados e alternativas menos promissoras

FP4/FP6 nativos com escalas por bloco são pertinentes a GPUs Blackwell compatíveis e a futuros experimentos, não aos Tensor Cores da 3070/4090. Um armazenamento FP4 não empacotado seguido de FP32 não explora essa computação. A pesquisa Base-13 mostra outra finalidade de FP4: componentes exatas para emular inteiros/FP64, em vez de uma simulação inteira de quatro bits.

Formatos FP5/FP7 personalizados, posits ou sistemas logarítmicos podem ser controles científicos de representação. No hardware disponível não oferecem um caminho aritmético rápido demonstrado para este stencil; conversões, operações transcendentais ou emulação por operação podem superar o custo de FP32. Não são a prioridade de desempenho. Uma emulação lógica correta deve arredondar cada operação especificada e pode ser útil como oráculo de erro, mesmo sendo lenta.

Esparsidade exata, decomposição de operadores e fusão temporal mudam a organização computacional; por isso são alternativas de maior diversidade que acrescentar mais um expoente a um codec. Aproximar o operador por baixo posto ou remover coeficientes é outra categoria de erro e deve ser avaliada separadamente, sem chamar a aproximação de simples escolha de precisão.

## 10. Projeto de um caminho Tensor Core específico

### 10.1 Dispatch e separação de responsabilidades

**[PROPOSTA]** A estratégia deve selecionar um plano de execução antes de alocar os buffers:

1. Resolver backend, tipos lógicos/físicos, operandos, produto, acumulação, modelo, escalas e capacidades requeridas.
2. Validar a GPU e a versão da API; estimar workspace/halos e recusar o modo incompatível de forma explícita.
3. Para modo convencional, usar o kernel correspondente e seu fluxo atual.
4. Para modo tensorial, usar preparação, layout, kernel e epílogo próprios, preservando o contrato físico e temporal.
5. Registrar backend efetivo, instruções, tile, fusão, escalas, fallback e bytes alocados junto do resultado.

Organizar a implementação futura em políticas numéricas, descrição matemática do operador, backend convencional, backend SIMD e backend tensorial. Evitar condicionais por nome de estratégia espalhadas pelo kernel atual. Parâmetros de execução e recursos podem ser comuns; as implementações de memória/sincronização devem permanecer próprias de cada backend. Falha de suporte não deve disparar fallback silencioso enquanto o rótulo diz Tensor Core.

### 10.2 Matricização concreta de uma derivada do Fletcher

Para uma direção, um warp pode produzir **16×8 pontos**, agrupando oito linhas independentes na outra direção. Para saída `i=0…15` e raio r=4, carregar 24 posições por linha, `B[k,j]=u[x0−4+k, linha_j]`. Definir:

\[
A_{i,k}=K_{k-i-4}\quad\text{se }-4\le k-i-4\le4;\qquad A_{i,k}=0\text{ fora disso}.
\]

Aqui `K_d` significa K0 no deslocamento zero e K|d| nos demais. A multiplicação `C=A B` produz exatamente a soma do stencil em aritmética real. Para operandos FP16/BF16, usar duas MMAs `m16n8k16`, com K=24 preenchido para **32**. O fator espacial pode estar no coeficiente ou no epílogo, com erro/overflow analisado. A matriz de pesos é fixa e pode ser pré-empacotada e reutilizada; B vem do estado e halos reais, não de um im2col global de todo o domínio.

![Diagrama do mapeamento de uma derivada de raio quatro para duas MMAs. Os zeros representam padding e estrutura do operador, não valores de campo medidos.](figuras/tensor_matricizacao_raio4.png)

O cálculo útil de uma derivada custa `2·16·8·9=2.304` operações, sob a convenção de dois FLOPs por produto-soma; as duas MMAs executam `2·16·8·32=8.192`. A **inflação é 32/9≈3,56**. Isso é um diagnóstico de custo da construção simples, não um limite ótimo de todas as transformações. Além disso, o fonte convencional explora simetria: cinco produtos e oito somas, antes do fator espacial, totalizam treze operações por ponto. Contra essa contagem, 64 operações matriciais por ponto correspondem a cerca de 4,92 vezes o trabalho. O fator 3,56 usa a convenção nominal de nove produtos-somas e não deve superestimar o trabalho do baseline real.

Na forma por diferenças, o centro precisa ser subtraído com o mesmo contrato que preserva constantes. Uma MMA com pesos arredondados cuja soma não fecha pode reintroduzir F01. Alternativas incluem tensorizar somas de diferenças já formadas, usar coeficientes/componentes que fechem exatamente ou corrigir o modo constante com análise explícita. O custo dessa preservação entra no benchmark.

Os dois campos podem ocupar grupos de colunas diferentes, aumentando reutilização dos mesmos pesos, desde que o layout preserve sua identidade. Os coeficientes espaciais do TTI entram **depois** das derivadas em um epílogo por ponto; movê-los para dentro da convolução como se fossem constantes muda o operador.

### 10.3 Derivadas mistas: separabilidade com controle de ordem

Em aritmética real, `Dxy=DxDy`, com stencil antissimétrico de raio quatro em cada eixo. Isso permite substituir uma combinação de até 64 vizinhos por dois operadores 1D com intermediário compartilhado. A estrutura não autoriza trocar a ordem dos coeficientes variáveis do meio: eles permanecem no ponto de saída.

**[PROPOSTA]** Calcular uma direção para um tile estendido, manter intermediários em registradores/shared e aplicar a segunda direção antes de escrever no global. É indispensável um **baseline convencional separável** com o mesmo arredondamento. Caso a versão tensorial ganhe da expressão original, parte do ganho pode vir dessa redução algorítmica e não de Tensor Core. A matriz de testes deve separar os dois efeitos.

XY, XZ e YZ têm padrões diferentes de acesso. O kernel atual usa tile shared para XY, janela de registradores para Z e leituras globais para termos XZ/YZ. Um kernel tensorial específico deve aproveitar essa estrutura com streaming em Z e halos, sem materializar seis grandes volumes derivados. Fazer seis kernels com escrita global de cada derivada pode anular o ganho.

### 10.4 HotSpot3D: sete pontos, fonte e fusão temporal

Uma construção direta de cada célula como dot de oito entradas — sete temperaturas e potência — tem K pequeno e pouca reutilização matricial. Replicar esse vetor para preencher uma matriz grande desperdiça computação. A formulação eficiente deve agrupar saídas vizinhas com coeficientes compartilhados, usando uma matriz estruturada de operador e uma coluna/epílogo para a fonte.

Os coeficientes são constantes por execução e a potência é espacialmente fixa. Isso favorece pré-empacotamento de pesos e potência e **fusão de passos**. Para o operador afim constante `T[n+1]=A T[n]+b`, vale em aritmética real `T[n+s]=A^s T[n]+Σ A^j b`. A implementação precisa usar os contornos corretos em cada passo e o mesmo termo fonte; aplicar uma potência da convolução interior nas faces como se fossem periódicas não é equivalente.

Uma fusão local de s passos exige halo de s células para o raio um. Para Fletcher, o halo cresce até 4s por direção e há fonte temporal e dois estados. O aumento de halo, trabalho redundante e shared limita s. Escolher inicialmente s∈{1,2,4}, medindo o custo total, em vez de assumir que maior fusão é melhor.

**Contrato de precisão:** se a estratégia original quantiza o estado a cada passo, um kernel fundido deve fazê-lo em cada passo lógico. Guardar os intermediários em FP32 por quatro passos e quantizar só no fim é outra estratégia e outro fator experimental. Observações, cópias periódicas e checkpoints também precisam ocorrer nos instantes corretos.

### 10.5 Layout, sincronização e otimização

**[PROPOSTA]** Usar leituras coalescidas, buffers shared alinhados, permutação/swizzle para evitar conflitos e pipeline com cópias assíncronas onde o alvo suportar. Pré-empacotar coeficientes constantes; evitar im2col global e chamadas GEMM minúsculas por célula/passo. Registrar o custo inicial separadamente e incluí-lo no tempo total quando a execução precisa dele.

Todos os lanes requeridos devem participar da mesma MMA. Tiles parciais devem mascarar dados de carga/saída, mantendo execução uniforme; não divergir o warp em torno de `mma.sync.aligned`. Zeros de padding são algébricos, não substitutos arbitrários dos contornos. O epílogo precisa impedir escrita duplicada e cobrir exatamente o interior; buffers e eventos não podem permitir leitura do passo futuro.

Uma opção adicional é capturar a sequência de lançamentos em CUDA Graphs quando ela for estável, medindo a redução de sobrecarga também no controle convencional. Isso não acelera a aritmética por si só. Layout persistente entre passos e pré-processamento de pesos só são úteis se seu custo e suas cópias forem contabilizados; a potência fixa do HotSpot pode ser preparada uma vez, o estado do Fletcher não. [Guia CUDA: grafos](https://docs.nvidia.com/cuda/cuda-programming-guide/04-special-topics/cuda-graphs.html).

O orçamento do SM deve incluir campos, halos, intermediários, escalas, buffers de pipeline, registradores e pesos. Dobrar buffers ou guardar muitas derivadas pode reduzir a ocupação a um bloco por SM ou causar spills. Afinar tiles por arquitetura e sem spill; ocupação máxima isolada não é o objetivo. Validar `ldmatrix`/MMA e instruções finais, medindo shared, memória local e tráfego global.

Na Ada, não usar um plano dependente de `wgmma`, TMA de Hopper ou `tcgen05` de Blackwell como se fosse portátil para SM89. O código pode compartilhar a abstração de operador, mantendo implementações de transporte e MMA específicas.

### 10.6 Esparsidade 2:4 e precisão emulada

Uma matriz Toeplitz de stencil contém muitos zeros, mas **esparsidade geral não é automaticamente esparsidade 2:4**. Aplicar uma máscara que mantém só dois pesos por grupo e zera o restante muda o stencil. O caminho sparse deve usar permutações/decomposições exatas à maneira de SPIDER e provar que `A_original B_original` é reconstruído, incluindo metadados e o eventual segundo produto.

Para emulação, decompor A offline e B por tile/passo. Um plano de Ozaki I deve escolher bits por componente com base no K efetivo, limitar produtos e soma int32 e recompor todos os pares relevantes. Ozaki II deve estimar a faixa assinada, escolher módulos e tratar cancelamento. Reutilizar resíduos/componentes entre derivadas e saídas pode reduzir conversões, mas persistir planos extras no global aumenta memória e tráfego. Ambos os planos precisam de um caminho para fonte, TTI e atualização que mantenha a fidelidade alvo.

### 10.7 Suporte de arquitetura e API

| Plataforma | Caminhos a considerar | Restrições relevantes |
|---|---|---|
| RTX 3070 / SM86 | FP16/BF16/TF32 e inteiro tensorial, SIMD, emulação por componentes | FP8 tensorial não é o caminho nativo de SM86 |
| RTX 4090 / SM89 | Idem, mais FP8 E4M3/E5M2 tensorial | Não há aceleração FP64 Tensor Core equivalente à A100; FP4/FP6 nativos não são opção |
| A100 / SM80 | FP64 tensorial, FP16/BF16/TF32/int, sparse | Não confundir seus picos e formatos com os de uma GeForce Ampere |
| Hopper / SM90 | Caminhos tensoriais e transporte específicos | WGMMA/TMA exigem implementação e sincronização próprias |
| Blackwell compatível | FP4/FP6/MX e emulações específicas | Distinguir SM100/103 de SM120 e capacidades por instrução/API |

A ISA PTX documenta MMA FP8 E4M3/E5M2 para **SM89+**. A ausência de FP8 na interface WMMA tradicional não significa ausência de Tensor Core FP8: PTX/CUTLASS ou APIs adequadas podem acessá-lo. Acumulação, ordem e tratamento de subnormais de MMA precisam ser considerados; não se presume reprodução da cadeia escalar RN. Novos formatos e instruções têm requisitos específicos, não apenas “GPU moderna”. [ISA PTX](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html).

O whitepaper Ada informa, para a RTX4090, picos densos aproximados de **82,6 TFLOP/s FP32**, **82,6 TFLOP/s TF32 Tensor**, **165,2 TFLOP/s FP16/BF16 Tensor com acumulação FP32**, **330,3 TFLOP/s FP8 Tensor com acumulação FP32** e **660,6 TOP/s INT8 Tensor**. Números com esparsidade ou acumulação FP16 são diferentes. São picos de catálogo, não os clocks/tráfegos medidos do projeto. [Whitepaper NVIDIA, apêndice A](https://images.nvidia.com/aem-dam/Solutions/Data-Center/l4/nvidia-ada-gpu-architecture-whitepaper-v2.1.pdf).

## 11. Avaliação de desempenho: o que os dados permitem afirmar

### 11.1 Controles medidos já disponíveis

| Benchmark / estratégia | Tempo total médio 248³ (s) | Interpretação |
|---|---:|---|
| Fletcher FP64 | 12,55133 | Referência de desempenho |
| Fletcher FP32 | 1,34192 | 9,35× sobre FP64; erro muito menor que nos codecs grosseiros |
| Fletcher FP16s | 1,18236 | 10,62× sobre FP64 e 1,135× sobre FP32; cálculo ainda FP32 |
| Fletcher DW32 | 8,05733 | 1,558× sobre FP64; erro de estado da ordem de 10⁻¹³ |
| HotSpot3D FP64 | 1,05892 | Referência de desempenho |
| HotSpot3D FP32 | 0,55488 | 1,91× sobre FP64 |
| HotSpot3D Q32d | 0,55552 | Tempo próximo de FP32; erro menor neste caso, com fatores adicionais alterados |
| HotSpot3D FP32d+SR | 0,56069 | Custo próximo de FP32; menor erro observado neste caso |
| HotSpot3D oz64 | 1,12488 | Não venceu FP64 no caso 248³ |
| HotSpot3D E4M3s | 0,12462 | 8,50× sobre FP64, **com campo final errado por faixa/saturação** |

Tempos são médias das 20 repetições de variabilidade. Não vêm dos GIFs/checkpoints. Melhor tempo de uma variante reprovada não é ganho útil com a precisão requerida. Também não se pode atribuir ao Tensor Core um ganho obtido hoje por armazenamento reduzido, pois não existe esse backend nos fontes atuais.

O relatório existente calcula banda efetiva a partir de um **limite mínimo** de bytes por atualização. Isso não é leitura direta de contadores DRAM nem prova isolada de kernel memory-bound. O profiling por Nsight Compute foi impedido por permissões na máquina documentada; não inventar porcentagens de saturação DRAM real. Usar esses limites para formular hipóteses e confirmar o gargalo com profiling autorizado no ambiente de medição.

### 11.2 Modelo de custo para decidir os protótipos

Para o candidato tensorial:

\[
t_{TC}=t_{carga/pack}+t_{quant/decomp}+t_{MMA}+t_{reconstr}+t_{epílogo}+t_{sync}+t_{cópias}.
\]

Um limite idealizado usa `max(bytes/BW, ρ·m·F/P_TC)`, em que ρ é a inflação da matricização e m o número de produtos da emulação. É um filtro de viabilidade, não uma previsão calibrada.

Na construção simples de uma derivada, ρ≈3,56. Para FP16/BF16→FP32 na Ada, a razão de pico sobre FP32 é ≈2: **o orçamento aritmético efetivo já é desfavorável antes de conversões**. Para BF16x9, o fator seria aproximadamente 32 vezes o trabalho útil antes de outros custos. Isso justifica não priorizar esse caminho como aceleração FP32 na 4090. Uma implementação melhor pode reduzir ρ e aumentar reutilização; é essa mudança que precisa ser demonstrada.

Para emulação FP64 por INT8, a diferença de pico em relação ao FP64 convencional da GeForce é muito maior. Há espaço teórico para vários produtos/componentes, consistente com os GEMMs medidos da literatura. Mas K curto, matrizes pequenas, conversões recorrentes e tráfego de escala podem impedir que o stencil alcance esse espaço. O ganho denso de 9,81/0,62 não é uma previsão de speedup do Fletcher.

Se uma fração p do tempo pode ser acelerada por um fator s, o limite de Amdahl é `1/[(1−p)+p/s]`. Aplicar ao tempo de kernels e ao total separadamente. No Fletcher, somente tensorizar derivadas deixa TTI/fonte/conversões; no HotSpot, cópias e alocação podem dominar certos workloads. Usar a decomposição medida de cada caso, e não uma porcentagem global extraída de outro domínio.

### 11.3 Comparação justa

Comparar: kernel original adaptado, melhor convencional com mesma formulação, SIMD, tensor denso, tensor sparse e emulações. Parear **mesma entrada, coeficientes, contornos, horizonte, erro-alvo e observações**. Uma fusão que reduz o número de quantizações ou uma separabilidade nova deve aparecer também no controle convencional. Informar pontos físicos atualizados por segundo e FLOPs úteis, separando-os das operações redundantes executadas.

Incluir workspace, memória efetiva por ponto e custo de início/fim. Não usar “FP4 ocupa quatro bits” se o contêiner ocupa um byte. Não comparar tempos de uma malha que FP64 não alcança como speedup contra FP64; isso é resultado de capacidade, outra métrica. Não esconder fallback nativo ou conversões FP64 sob a categoria emulada.

## 12. Validação rigorosa e desenho experimental proposto

### 12.1 Etapa de diagnóstico antes de ampliar estratégias

**[PROPOSTA]** Congelar os resultados atuais como baseline. Criar identificadores/versionamento novos para cada correção. Os testes abaixo devem preceder a campanha grande:

| Nível | Fletcher | HotSpot3D | Oráculo / aceitação |
|---|---|---|---|
| Codec | RN/SR, extremos, sinais, subnormais, escalas e saturação | Idem, incluindo diferenças Q32 e domínio Ozaki | Enumeração de níveis exatos e aritmética racional/MPFR independente |
| Operador local | Constante, linear, polinômios, Fourier; todos os termos mistos e p/q | Campo uniforme, balanço de soma, faces e nz=2 | Fórmula independente; manter invariantes quando o contrato promete |
| Um passo | Estado atual/anterior e fonte; operador original versus transformado | Mesmo T/P e pesos absolutos/delta | Comparar estágio por estágio; localizar primeiro erro |
| Trajetória | 1, 5, 20, 100, 500 passos e horizonte maior escolhido | Passos curtos e longos em geometrias cúbica e delgada | Campo completo, traços e máximos; nenhuma aprovação só por finitude |
| Memória/dispatch | Halos, tiles parciais e dois estados | Faces, tamanhos não múltiplos, fontes extremas | Sanitizers; cobertura exatamente uma vez; backend efetivo |
| ISA | SIMD/MMA esperado e ausência de caminhos proibidos | Idem para cada kernel | PTX e SASS do binário medido; contadores tensor quando disponíveis |

Para BF16, executar primeiro a ablação de F01 com constantes e modos longos. Depois variar separadamente precisão do modelo, cálculo e acumulação. Para H01, usar resfriamento com potência zero/baixa e aquecimento com potência alta; comprovar a faixa completa antes de medir tempo. Para C01, probabilidades 1/2, 1/1024 e caudas menores, com ambos os sinais, incluindo fronteiras do formato e distribuição do RNG.

Um teste CPU que chama o mesmo codec prova concordância de execução, não independência matemática. Preservar esses testes, acrescentando oráculos independentes. Os testes existentes que só verificam determinismo, memória local zero e ausência de NaN não aprovam fidelidade. Em particular, alguns modos Fletcher low-bit não têm uma asserção de acurácia física no teste estendido.

### 12.2 Validação física/numérica e métricas adicionais

Preservar os critérios de aplicação já adotados e apresentar L2, RMSE e erro máximo juntos. No Fletcher, medir também deslocamento de fase/tempo de chegada em receptores, velocidade aparente da frente, espectro do erro e crescimento de modos longos. Esses indicadores devem ser definidos antes da seleção dos melhores candidatos; não mover a tolerância depois de observar quem passa.

No HotSpot, usar recorrência uniforme e balanço térmico com fonte/ambiente e faces corretos. Para positividade/faixa invariante, provar as premissas dos pesos efetivos, não só dos coeficientes de alta precisão antes da conversão. Nos emulados FP64, separar precisão da entrada, cálculo dos coeficientes, operações e saída; usar precisão maior em pequenos casos para avaliar o erro do próprio FP64 de referência quando necessário.

Gravar `p` e `q`, porque a fonte e o acoplamento podem saturar q mesmo quando p parece limitado. Registrar antes da quantização: máximos, não finitos, quantidade de clips e magnitude excedente, amostrados sem contaminar os tempos principais. Saturação final zero não detecta necessariamente uma saturação anterior. Usar campanha numérica separada da cronometrada.

### 12.3 Projeto por código e fatores

**Fase 1 — coleta/controle.** Um desenho bloqueado por GPU e workload deve explicitar backend, família aritmética, precisão do estado/modelo, arredondamento, escala, tile e profundidade temporal. Fazer um fatorial de diagnóstico pequeno e depois selecionar uma fração justificável para os fatores caros. Evitar uma longa sequência OFAT como substituto de DoE para os efeitos acoplados.

Blocos iniciais recomendados:

1. **Correções:** BF16 operador original/diferenças × modelo FP32/BF16 × cálculo FP32/BF16; HotSpot escala inicial/invariante × RN/SR; codec SR antigo/corrigido em oráculo independente.
2. **Formulação e backend:** convencional direto/separável × SIMD/tensor quando aplicável, mantendo o contrato numérico equivalente.
3. **Tensor:** formatos nativos selecionados × tiles válidos × fusão {1,2,4}; emulação com quantidade de componentes/módulos explícita e limite de erro.
4. **Generalização:** homogêneo/heterogêneo, amplitudes de fonte definidas, domínio pequeno/grande e geometria cúbica/delgada. Não alterar esses parâmetros somente para favorecer uma estratégia.

Executar 20 repetições de tempo para os candidatos finais, conforme a proposta da Etapa 1, com ordem aleatorizada no bloco. Usar pilotos para descartar inviabilidade sem fingir que três repetições substituem automaticamente as vinte. Sementes de entrada e de SR têm papéis distintos; trajetórias SR independentes são outra dimensão, com quantidade justificada por intervalos de incerteza.

**Fase 2 — análise posterior.** Preservar dados brutos, recusas de recursos, falhas numéricas, seeds, ordem, hashes de código/entradas/modelo, flags, versões, arquiteturas, clocks e potência. Gerar tabelas e gráficos por código. Não remover outliers automaticamente; manter marcações e uma análise de sensibilidade. Para performance e erro probabilístico, usar intervalos adequados ao desenho e não declarar significância ou causalidade só por diferença de médias.

### 12.4 Critério para afirmar ganho real de Tensor Core

Uma estratégia só pode receber a conclusão **“ganho tensorial validado neste domínio”** depois de cumprir simultaneamente:

1. Mesma discretização real, fonte e contornos, ou alteração explicitamente declarada e aprovada como outra abordagem.
2. Precisão/erro dentro do critério predefinido em todos os casos do escopo declarado.
3. MMA/IMMA tensorial presente no binário e backend efetivo registrado; nenhuma inferência apenas pelo tipo FP16/FP8.
4. Tempo incluindo preparação, conversão, reconstrução, epílogo e cópias relevantes, comparado ao melhor controle convencional correspondente.
5. Resultado repetido e com incerteza, sem obter vantagem por pular quantizações/passos ou alterar as observações.

É perfeitamente possível demonstrar que um caminho é matematicamente correto e numericamente adequado, mas mais lento. Esse é um resultado científico útil, não motivo para omitir a estratégia. Nesta etapa, nenhum caminho Tensor Core do projeto satisfaz esses cinco itens porque ainda não foi implementado/medido.

## 13. Sequência recomendada de implementação futura

**Primeiro, resolver as causas prioritárias.** Especificar e testar H01/C01/H02/H03; isolar F01 com a ablação BF16 e reformulação que mantém constantes. Atualizar a classificação dos resultados históricos sem apagar os dados. A instrumentação deve separar finitude, saturação, validade do domínio e fidelidade.

**Depois, estabelecer computação reduzida convencional forte.** FP16 adimensionalizado por diferenças e `half2`; BF16 estruturado; ponto fixo inteiro com limites explícitos. Isso atende ao requisito de computação/armazenamento coerentes e fornece baselines que evitam atribuir ao Tensor Core ganhos de reorganização do algoritmo.

**Em seguida, prototipar o tensor com duas metas distintas.** Para baixa precisão nativa, avaliar E4M3 por blocos e FP16/BF16→FP32, exigindo erro e custo completos. Para alta fidelidade na 4090, priorizar a viabilidade de **INT8/Ozaki I/II** sobre as derivadas Fletcher, com epílogo de precisão coerente e comparação contra DW32/FP64. No HotSpot, começar pelo operador constante com fusão e fonte correta, comparando com oz64 e delta convencionais.

**Só então expandir para sparse e arquiteturas novas.** Aplicar transformações 2:4 exatas, mapeamentos de reutilização de PrismStencil e testes cuBLAS13.0u2+ em ambiente separado. Reservar BF16x9 nativo e FP4/FP6 para plataformas compatíveis; não consumir o esforço principal em emulação lenta de formatos sem perspectiva de vantagem na Ada.

Essa ordem maximiza a informação adquirida por protótipo. **Não há fundamento para declarar neste relatório uma implementação nova “comprovadamente eficiente” no Fletcher/HotSpot3D:** seria necessário implementá-la e medi-la, o que contraria o escopo sem alteração de código desta etapa. Há, sim, falhas demonstradas, mecanismos matemáticos verificáveis, benchmarks primários relevantes e projetos executáveis com critérios claros de sucesso/rejeição.

## 14. Entrega, verificações realizadas e pendências concretas

**Documentos e evidências produzidos:** este relatório Markdown e sua versão PDF; sete figuras diagnósticas; tabelas CSV das estratégias e dos 3.800 checkpoints; verificações aritméticas JSON; dossiês de contexto com rastreamento por função; proveniência e comparação de hashes dos fontes. A decisão documental foi registrada em `docs/06-decisoes-e-pendencias.md`, sem autorizar a implementação das propostas nem alterar o histórico de decisões.

**Verificações desta investigação:** leitura dos 3.800 planos xz; inspeção das pranchas de todas as estratégias; conferência dos formatos/escala/ordem dos buffers; análise dos 80 identificadores dos dois benchmarks; reprodução no host do defeito de constante BF16, da faixa FP8 HotSpot, do ponto fixo BF16 térmico e dos contraexemplos do codec; 1.644 casos RN positivos; integridade do consolidado; comparação do código numérico com o commit de propagação; verificação final de que fontes, testes e runners não foram modificados. Os resultados ficam em `dados/` e `contexto/`.

**Não executado nesta etapa:** compilação/modificação de kernels, nova suíte GPU, sanitizers novos, ablação GPU, profiling, implementação Tensor Core e benchmark dos candidatos. Testes existentes foram lidos como evidência do que cobrem, sem declarar que foram reexecutados agora.

**Pendências que condicionam conclusões específicas:** contribuição causal de cada fator no BF16 completo; alcance do defeito SR nas trajetórias; ocorrência de diferenças Q32 fora de int32 em entradas reais; domínio geral do oz64; campos visuais HotSpot equivalentes aos do Fletcher; fidelidade de FP16 adimensionalizado; suporte e desempenho do backend tensorial no binário efetivo; vantagem de emulação incluindo reconstrução e epílogo.

## 15. Índice dos artefatos e reprodutibilidade da análise

| Artefato | Finalidade |
|---|---|
| `dados/proveniencia.json` | Campanha, contagem de amostras, hashes de entradas textuais e ausência de novas execuções GPU |
| `dados/code-baseline.json` e `verificacao-final.json` | Impressões digitais dos 130 arquivos de código/testes/experimentos/build antes e depois |
| `dados/fletcher_plane_timeline.csv` | Métricas por estratégia e checkpoint; plano xz identificado |
| `dados/fletcher_final_plane.json` | Métricas no último plano por modo |
| `dados/fletcher_final_output_stats.json` | Estatísticas completas exportadas pelo solver, separadas das do plano |
| `dados/estrategias_248.csv` | S/C/A/modelo, 20 repetições de tempo e erros disponíveis por modo |
| `dados/independent_numeric_checks.json` | Pesos BF16, símbolo, resoluções e casos RN/SR |
| `dados/codec_sr_header_host.csv` | Oito contraexemplos obtidos por chamada direta do header C++ original no host |
| `dados/hotspot_failure_checks.json` | Faixas FP8, exemplo de estagnação e traço BF16 de uma atualização |
| `contexto/fletcher/` | Contratos e encadeamento de funções, com linhas dos fontes |
| `contexto/hotspot/` | Inventário dos 42 modos, escalas, kernels e oráculos |
| `figuras/` | Pranchas e diagnósticos derivados dos checkpoints existentes |

Para recomputar as métricas dos planos: ler o manifesto de cada estratégia, extrair o bloco xz depois de `nx·ny` elementos, converter segundo o dtype e comparar com o FP64 do **mesmo passo**. Usar float64 na análise, sem rescalar arquivos já exportados como f32. Calcular L2 como raiz da soma dos quadrados, dividida pela norma do plano FP64; cosseno como produto interno normalizado. O tempo é `step·dt`, não a duração do GIF. As pranchas fixam `p` em ±0,014 e diferença em escala log de 10⁻¹⁴ a 10¹.

As verificações de pesos usam RN-even BF16 por arredondamento dos bits FP32, com cada operação arredondada na ordem da expressão. O símbolo usa os pesos BF16 exatamente representáveis e uma malha de 1.000.001 números de onda em [0,π]; a fronteira positiva reportada tem essa resolução, não precisão analítica arbitrária. Os testes RN enumeram níveis positivos exatos e os dois lados/meio de cada intervalo. Os contraexemplos SR comparam a fórmula de probabilidade com o ramo de saída antecipada do fonte; não dependem de uma simulação de onda nova.

Os arquivos brutos e os resultados históricos foram preservados. Nenhum commit foi criado nesta investigação.
