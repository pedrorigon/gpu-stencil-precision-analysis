# EXP-20261116-02 — Versões dos kernels Tensor Core do Fletcher

**Início** 16/11/2026 · **Estado** resultados na Tupi, validação na Grace pendente · **Registro retrospectivo**

## Antes da execução

### 1. Contexto e motivação

Os kernels Tensor Core v1 tinham custo alto no Fletcher. Os perfis apontavam
barreiras, tráfego interno, divisões e, no caminho inteiro, custo crescente com
a propagação. A DEC-048 autorizou investigar a organização e o arredondamento
dos intermediários em versões separadas.

### 2. Perguntas, hipóteses e expectativas

Os critérios registrados na DEC-048 exigiam os mesmos estados finais da v1
em `p` e `q`. A hipótese mecânica era reduzir conflito, sincronização ou
instruções inteiras, com o efeito de cada mudança inspecionado no perfil.

### 3. Metodologia experimental

Versões `tc16v2` a `tc16v10` e `tci8fp64v2` a `tci8fp64v5`. Comparar cargas pequenas
com blocos parciais e o domínio físico 248³ em 500 passos. Verificar ISA,
sanitizer e igualdade determinística. Usar Nsight Systems para tempo e Nsight
Compute para contadores, inclusive nos passos 11 e 301 do caminho inteiro.
Comparar desempenho dentro da sessão, com o FP64 local e a versão anterior.

## Depois da execução

### 4. Análise reproduzível

`catalog-v1` fixa a série até `e7aab48`. Os perfis estão no acervo
`~/stencil-validacao/tensor-v2/`. Exemplos são `tupi1-838375-extraido/`,
`tupi2-838392-extraido/` e `tupi4-838424-extraido/`. Reproduzir a comparação
com as tabelas Nsight, o SASS e os logs CTest da sessão. Os testes de versões
estão em `tests/correctness/test_precision_v2*.py` na revisão da coleta.

### 5. Resultados e interpretação

[VALIDADO] `tc16v8` igualou os bits de `tc16` em 248³ e teve tempo próximo de FP32
nas sessões da RTX 4090 correspondentes. Na tupi4, job `838424`, os seis testes
passaram, e `p` e `q` de `tci8fp64v5` coincidiram com a v1 na mesma carga.

| Implementação | Tempo médio de kernel por passo na sessão, ms | Razão sobre o FP64 da sessão | Instruções por ponto, passos 11 / 301 |
|---|---:|---:|---:|
| FP64 nativo | 23,594 | 1,00 | — / 36 |
| `tci8fp64v4` | 29,325 | 1,24 | 506 / 747 |
| `tci8fp64v5` | 22,765 | 0,96 | 526 / 581 |

O perfil indica menor crescimento das instruções de quantização e quociente,
com custo inteiro ainda expressivo. Os tempos são de uma sessão nessa placa e
carga. O job `838393` para a grace1, que abrange versões inteiras até v4, estava
`PENDING (Resources)` em 17/11.

### 6. Conclusões e próximos passos

A equivalência das versões verificadas permite tratá-las como implementações
da mesma estratégia. A velocidade observada motiva E8 e a conferência na Grace.
O efeito sobre a conclusão do artigo depende das cargas, da precisão efetiva e
dos controles no desenho publicado.
[Catálogo e ablação previstos no plano](../../docs/11-plano-execucao-pesquisa.md)
