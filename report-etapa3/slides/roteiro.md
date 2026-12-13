# Roteiro da apresentação final (10 minutos)

Dez slides, quase só figuras: recortes das do relatório que mostram o ponto principal de cada resultado. A explicação fica
na fala. O tempo ao lado de cada título é a meta acumulada. Os números são os do relatório e podem ser arredondados na fala.

## 1. Capa (0:15)

A pergunta em uma frase: qual é a estratégia de precisão mais rápida que ainda respeita o erro aceitável, em dois stencils
3D de física oposta (difusão térmica e propagação de ondas).

## 2. Projeto experimental (1:10)

Cada linha é um experimento; cada quadrado, uma combinação de estratégia e carga; cada tira, um bloco numa ordem sorteada por
código, com semente registrada. O de tempo cruza 65 estratégias com oito cargas, dez vezes na RTX 4090 e dezesseis na GH200.
Os outros medem energia, o efeito de cada bit, o arredondamento e a evolução do erro. Variar tudo junto mostra a interação. O
modelo misto trata a placa e o bloco como aleatórios: as dez execuções vêm de duas placas e não são independentes.

## 3. Controle experimental, reprodutibilidade e uso de IA (2:05)

Em cima, o que cada execução controla e grava. À esquerda, as duas fases: a coleta grava brutos e hashes, publicados em Git
LFS; a análise é código (R, notebooks Quarto), e o relatório e estes slides saem dele. Uma guarda interrompe a compilação
quando uma frase deixa de valer para os dados. À direita, as plataformas: a RTX 4090 entra em todos os experimentos, a L40S
só no de energia e a GH200 no de tempo, só com o Fletcher. Na caixa, o uso de IA: como *pair programming* no
desenvolvimento do ReproHPC e do HPCAtlas, na execução e coordenação dos experimentos e na análise e escrita dos resultados,
com o Claude Code e o Codex.

## 4. Tempo de execução (3:30)

Tempo por bilhão de células ao longo das oito cargas, em escala log. Em cinza, todas as outras estratégias: a maioria fica
acima do FP32. Em cor, sete. No Fletcher, os 16 bits ficam logo abaixo do FP32 (o FP16 leva 6,42 contra 7,67 s na maior
carga); o FP64 custa cerca de dez vezes o FP32 na RTX 4090 e só o dobro na GH200; o double-word fica entre os dois; os
Tensor Cores, FP16 e TF32, ficam acima do FP32. No HotSpot3D, as faixas verdes marcam onde o estado cabe na L2. Na faixa
escura, só o FP16 cabe, e ele leva menos de um quarto do tempo do FP32 (0,11 contra 0,46 s); fora da cache, a metade (9,21
contra 18,18 s).

Cada ponto em cor é o boxplot das execuções, dez na RTX 4090 e dezesseis na GH200, na escala do próprio eixo. Quase todas
as caixas viram um traço, porque as execuções de um ponto variam menos de 2 %. A caixa só abre onde as duas RTX 4090 diferem
mais, até 7 %: no double-word do Fletcher e, no HotSpot3D, no TC FP16 e nas cargas menores.

## 5. Estado final: Fletcher (4:05)

O estado no fim da simulação de todas as estratégias, com a referência em FP64 no canto. Não é preciso ler os nomes: quase
todas reproduzem a onda; o BF16 deixa um granulado atrás da frente, e os formatos de 8 bits, marcados com † porque a triagem
os excluiu, a destroem.

## 6. Estado final: HotSpot3D (4:45)

A temperatura da camada central no fim da simulação. As de 32 bits e as com incremento reproduzem o chip aquecido; os estados
de 16 e 8 bits puros, no fim da lista, nem esquentam: o incremento de cada passo se perde no arredondamento. O Q12 termina
vários kelvins abaixo.

## 7. Evolução do erro (5:55)

O erro ao longo da simulação, seis estratégias por aplicação: a diferença para o FP64 no mesmo passo, ponto a ponto, dividida
pelo valor do FP64, com a mediana entre os pontos da malha; quanto mais alta a linha, pior. Embaixo, as emulações do FP64
ficam perto de 10⁻¹⁴, muito abaixo do FP32, que fica perto de 10⁻⁵. No Fletcher, o erro cresce em todas: o FP16 vai de cerca
de 0,1 % para 0,75 % do valor; o Q12, de 0,4 % a 50 %, porque o passo do ponto fixo não encolhe com a onda; o E4M3 bate em
100 %, porque guarda zero na maior parte da frente da onda. No HotSpot3D, o FP32 acumula até o fim, porque o arredondamento ao
mais próximo erra sempre para o mesmo lado, e o incremento reduz esse erro. Com o incremento em FP16, o RN chega a quase 1 %,
e o SR termina mais de cem vezes abaixo: sem viés, fica a cerca de um valor representável do próprio formato.

## 8. Bits e arredondamento (6:45)

Os quatro painéis seguem o mesmo padrão: RN em pontos azuis, SR em caixas laranja, a reta ajustada e, ao lado, n, a
inclinação com o IC e o R². Em cima, o experimento de bits: a inclinação fica em torno de −1, ou seja, cada bit corta o erro à
metade. Embaixo, o de arredondamento. Na onda, o SR só soma ruído e não ganha do RN. Na difusão, o erro do RN é viés e se
afasta da reta; o SR o elimina e erra de dez a centenas de vezes menos com os mesmos bits.

## 9. Escolha da estratégia (8:25)

As estratégias até a escolhida, em ordem de tempo na maior carga, mais algumas de Tensor Cores e o FP64 de referência. À
esquerda, o tempo de cada uma nessa carga: o boxplot das execuções, em escala log, com a mediana em segundos ao lado. Quase
todas as caixas viram um traço, porque as execuções variam menos de 2 %; só os Tensor Cores FP16 do HotSpot3D abrem a caixa,
porque ali as duas placas diferem cerca de 5 %. À direita, o pior erro final de cada uma entre as oito cargas, cheio se ela
passa no critério registrado nas oito. Basta descer até o primeiro ponto cheio.
No Fletcher, os 16 bits são os mais rápidos, mas o critério os reprova nas malhas grandes; a escolha é o FP32, com 7,67 s
contra 79,21 s do FP64; os Tensor Cores levam de 30 a 40 s. No HotSpot3D, as mais rápidas erram acima de 0,001 K. Na maior
carga, o FP32 com incremento também passaria e é um pouco mais rápido, mas falha em cinco das oito cargas; a escolha é o FP32
com incremento e SR, com o tempo do FP32 e a metade do FP64.

## 10. Conclusões e limitações (9:40)

Ler os tópicos das conclusões. Nas limitações: sem uma GPU Blackwell para validar as hipóteses na arquitetura mais recente; o
HotSpot3D não rodou na GH200 por falta de tempo hábil; só duas placas RTX 4090; e a avaliação ficou restrita a duas
aplicações, de modo que o próximo passo é testar as conclusões em uma diversidade maior de aplicações stencil.

## Perguntas prováveis

- **O que é o ponto no erro da escolha?** O pior erro da estratégia entre as oito cargas. Para uma estratégia e uma carga, o
  resultado é sempre o mesmo: o RN é determinístico, e no SR as sementes são fixas e o ponto é a mediana delas. A estratégia é
  aprovada se o pior caso passa no critério.
- **Por que não mostrar o erro em ULP?** O ULP conta o erro em degraus do próprio formato, e os degraus têm tamanhos muito
  diferentes: o do FP32 é minúsculo, e o do E4M3, do tamanho da onda. Por isso o FP32 aparece com centenas de degraus e erro
  relativo de 0,003 %, e o E4M3 com dois degraus e erro de 100 %. O erro relativo ao FP64 se lê do mesmo jeito em todos os
  formatos; o relatório traz o ULP na Figura 17.
- **Por que o E4M3 chega a 100 %?** Os valores da frente da onda caem abaixo do menor número normal do E4M3 (cerca de
  0,016), onde o espaçamento entre vizinhos fica fixo em cerca de 0,002. Na maior parte da frente, ele guarda zero: em relação
  ao FP64, o erro é 100 %, e o formato perdeu a onda.
- **Por que o Q12 cresce tanto no Fletcher?** O ponto fixo tem o mesmo passo em toda a faixa. A onda perde amplitude ao se
  espalhar, e o erro absoluto do Q12 cresce só algumas vezes; dividido por valores cada vez menores, chega à metade do valor.
  No ponto flutuante, o passo acompanha o valor, e o erro absoluto do FP16 até cai.
- **E o intervalo de confiança do tempo?** Está nas Figuras 8 e 11 do relatório, para a razão contra o FP32. Na RTX 4090,
  vem do modelo misto, que conta a placa como efeito aleatório e dá a mesma meia-largura a todos os pontos: ±0,78 % no
  Fletcher e ±3,3 % no HotSpot3D. Na GH200, vem do bootstrap dos blocos dentro de cada placa: até ±0,22 %. Os slides mostram
  as próprias execuções.
- **Por que só algumas estratégias nos gráficos de tempo, evolução e escolha?** Os slides mostram as que resumem cada
  resultado; as 65 aparecem em cinza no slide 4, nos slides 5 e 6 e em todas as figuras do relatório (tempo, custo, erro
  final, campos e escolha).
- **Quanto variam as execuções?** Pouco, e quase só entre placas. Dentro de uma placa, o tempo se repete com décimos de por
  cento; as duas RTX 4090 diferem em alguns por cento, e as quatro GH200 quase coincidem (seção 4.1 do relatório). Por isso a
  placa entra no modelo como efeito aleatório, e as dez execuções não contam como independentes.
- **Quais eram as hipóteses?** Três, registradas antes da coleta com a regra de decisão (Tabela 4 do relatório). Cada uma
  vira subtestes, e um subteste passa quando o IC de 95 % da razão, no modelo misto, fica do lado previsto da margem de 5 %,
  com correção de Holm. Cache: os 16 bits ganham mais quando o FP32 sai da L2 (confirmada, 36 de 36). Unidade: na mesma
  conta, os Tensor Cores vencem os CUDA Cores (confirmada, 16 de 16; levam metade do tempo). Emulação: o double-word vence
  o FP64 nativo em todas as cargas (não confirmada, 9 de 16; no HotSpot3D, só na menor, porque move os mesmos bytes).
- **Por que só duas placas?** O plano previa três; a terceira desacelerava por temperatura e saiu. A diferença entre placas
  domina o IC, e por isso a placa entra no modelo como efeito aleatório. Dentro de uma placa, o tempo varia décimos de por
  cento.
- **Por que reprovar o FP16 no Fletcher, se ele erra menos que o método?** O critério, registrado antes dos dados, é o erro
  máximo de cada plano relativo ao maior valor do plano. À frente da onda a referência é minúscula, o FP16 a zera, e o erro
  relativo vale 1. Foi aplicado como registrado; a proposta é dar a ele um piso numa próxima coleta.
- **Por que os Tensor Cores não ganham?** Cada direção do stencil vira um produto por uma matriz quase toda de zeros. Na
  mesma conta, a unidade leva metade do tempo dos CUDA Cores, mas os tiles custam cerca de quatro vezes o FP32 escalar.
- **O tempo inclui as cópias?** A métrica principal é o tempo de kernels, numa região de pelo menos 2 s com CUDA Graph. O
  tempo total, com alocação e cópias, fica poucos por cento acima (tabela de recursos do relatório).
- **Por que a evolução não tem as 65 estratégias?** Ela foi gravada para um exemplar de cada família de estratégias, como
  previa o protocolo: 21 estratégias, dez instantes cada. O experimento de tempo gravou só o estado final das 65. A escolhida
  do HotSpot3D, o FP32 com incremento e SR, não está entre elas; o exemplar da família dela é o FP32 com incremento.
- **O erro não deveria sempre crescer com os passos?** Em relação aos valores, cresce: na onda, o FP16 vai de cerca de 2
  para 10 ULP, e o FP32, de 10 para mais de 300; o que cai é o erro absoluto, porque a amplitude da onda cai. Na difusão,
  cresce quando o arredondamento tem viés (RN). Com SR, que não tem viés, o incremento FP16 fica perto de 1 ULP do formato o
  tempo todo; em kelvins ele cai porque o FP16 guarda a diferença para 400 K, que encolhe conforme o chip esquenta.
- **E a energia?** Segue o tempo nas duas GPUs medidas. O FP64 perde menos em energia que em tempo, porque consome menos
  potência.
- **Como a IA foi usada?** Como *pair programming* no desenvolvimento do ReproHPC e do HPCAtlas, na execução e coordenação
  dos experimentos e na análise e escrita dos resultados, passo a passo e com a aprovação do autor em cada coleta, commit e
  publicação. Diga aqui, com as suas palavras, como você conferiu os resultados e o texto.
