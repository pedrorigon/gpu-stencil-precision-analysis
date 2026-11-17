# EXP-20261117-01 — Refinamento FP64 e adequação

**Início** 17/11/2026 · **Estado** reanálise local verificada, coleta interrompida

## Antes da execução

### 1. Contexto e motivação

O erro por plano da onda e o limite fixo em K da campanha anterior usavam
escalas distintas da discretização. A DEC-050 aprovou RMSE por campo
e refinamento FP64, com as condições físicas, temporais e espaciais compatíveis.
[DEC-045](EXP-20261112-01-validacao-estrategias.qmd) ·
[DEC-046](EXP-20261113-01-criterio-dominio.md)

### 2. Perguntas, hipóteses e expectativas

As diferenças FP64 decrescem ao refinar, em uma faixa acima do arredondamento e
com a mesma direção dominante? É possível obter um denominador confiável para
κ nas cargas escolhidas? O teste deve registrar a ordem observada e preservar
como indeterminados os casos de piso, falta de convergência ou referência
incompatível. A hipótese e os critérios antecedem a coleta.

### 3. Metodologia experimental

Job `838455`, partição Tupi, tupi6 excluída, revisão `44175d7`, CUDA 12.9.
Executar FP64 em `dt`, `dt/2` e `dt/4` nas cargas DEC-045. No Fletcher, guardar
`p` e `q` e levar as amplitudes à escala base. No piloto térmico, usar a
mesma função inicial, quatro camadas e refinamento horizontal por 3 e 9 com
centros coincidentes, no passo temporal mais fino. Separar coleta de acurácia
das medições de desempenho. Verificar suporte, ordem e alinhamento antes de
derivar a adequação para um campo com referência de mesmo SHA-256.

## Depois da execução

### 4. Análise reproduzível

O comando `analysis/numerical_adequacy.py` da revisão `44175d7` lê tentativas históricas
e, quando disponível, `collection/refinement.json`. Registra proveniência, RMSE,
estimativas por campo, κ e motivos de indeterminação. A tentativa está preservada
em `~/stencil-refinement/44175d7/tupi3-838455/` com o tar e o recibo. O caminho da
reanálise inicial no checkout de pesquisa é `results/tmp/cc3ece1-adequacy-r1/`.
[Comandos e critérios](../../docs/11-plano-execucao-pesquisa.md)

### 5. Resultados e interpretação

[VALIDADO localmente] A reanálise processou 2.561 tentativas da validação.
Foram 904 avaliações indeterminadas de `p` e `q` por falta de RMSE interior
e 452 indeterminadas de temperatura por falta de refinamento espacial pareado.
São lacunas de evidência para a DEC-050, associadas aos campos e às cargas.
Os 41 testes de coleta e cálculo passaram com cerca de 99% de cobertura
dos módulos novos.

[VALIDADO] Em 17/11, o job `838455` rodou na tupi3 das 19:39:12 às 19:41:54
(horário de Brasília) e terminou em `FAILED`, com saída `1:0`. O build
CUDA 12.9 e as 26 verificações do comparador passaram. A gravação de
`execution.json` do primeiro nível temporal Fletcher falhou com um
`TypeError` porque o comando continha um `PosixPath`. O traceback está em
`~/stencil-jobs/stencil-refinement-838455.out`. O SHA-256 de `raw.tar` foi
verificado e corresponde a
`9ec60e3b32635d4b82e08824ba69c0bcb7ba1a1cc035bbdf3eddeaf980203d51`.
O tar contém saídas parciais. A série de refinamento ficou incompleta e
nenhuma ordem de convergência ou adequação foi estimada a partir desta tentativa.

### 6. Conclusões e próximos passos

A próxima tentativa exige corrigir a serialização do comando e verificar a gravação
do JSON antes de submeter em uma nova alocação. A reanálise estabeleceu os dados
a obter para julgar as estratégias. O piloto
térmico pode validar o procedimento no plano com camadas fixas. A decisão sobre
as cargas sintéticas históricas e o Fletcher depende de séries espaciais
fisicamente compatíveis. A exclusão científica de estratégias depende dessa
reavaliação. [Retomada de R1 e R2](../../docs/11-plano-execucao-pesquisa.md)
