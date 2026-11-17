# EXP-20261031-01 — Baselines e regressões

**Início** 31/10/2026 · **Estado** [VALIDADO] corretude e ambiente · **Registro retrospectivo**

## Antes da execução

### 1. Contexto e motivação

Estabelecer referências computacionais antes de medir precisão reduzida. O Rodinia e
o Fletcher originais foram preservados em `third_party/` para regressões. A incorporação
pressupunha conferir qual buffer contém o estado final no HotSpot3D e reproduzir o FP32
do Fletcher.

### 2. Perguntas, hipóteses e expectativas

Os critérios de regressão registrados nas DEC-003/004/018 exigiam saída no passo
solicitado, igualdade com a referência CPU para políticas equivalentes e regressão
do Fletcher adaptado contra o original. As verificações físicas de ondas cobriam
velocidade e simetria. A formulação original está nas decisões e nos testes.

### 3. Metodologia experimental

RTX 3070 de desenvolvimento. Comparar Rodinia original e adaptado, passos pares e ímpares,
campos FP32/FP64, políticas reduzidas e referências independentes. Validar estado e
instrumentação, inclusive bordas e acessos de memória. Repetir CTest no sistema, no
shell Nix e na imagem OCI via Apptainer.

## Depois da execução

### 4. Análise reproduzível

Fontes Rodinia 3.1 `366b283` e Fletcher `93dd120`, harnesses em `tests/`, manifestos
de fontes em `third_party/` e registro histórico em `docs/06`. Os pilotos locais
daquele dia foram descartados conforme DEC-022. Os resultados aqui se baseiam nos
testes e no registro versionado. [Decisões e evidências](../../docs/06-decisoes-e-pendencias.md)

### 5. Resultados e interpretação

[VALIDADO] A regressão confirmou o problema do buffer final do Rodinia e a correção na
cópia adaptada. As 11 suítes CTest passaram nos três ambientes registrados. As dez
estratégias iniciais do HotSpot3D foram idênticas à emulação CPU no build sem contração
FMA. No Fletcher, a regressão FP32 passou em 26 de 26 verificações, e os testes físicos,
em oito de oito.

### 6. Conclusões e próximos passos

As referências e o ambiente instrumentado sustentaram a passagem para coletas controladas.
O desempenho com interferência da estação de desenvolvimento orientou a escolha de
sessões com controle de hardware e do PCAD.
[Estudo padronizado seguinte](EXP-20261108-01-estudo-padronizado.md)
