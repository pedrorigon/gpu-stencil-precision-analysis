# Emenda ao plano de análise: blocos atômicos aninhados em sessões

**[APROVADA pelo usuário em 25/11/2026, DEC-073.]** Esta emenda complementa o [plano de análise](09-plano-de-analise.md), que passa a remeter a ela no §1, no §5 e no §7. O código que a implementa (`analysis/factorial/R/model.R` e `bootstrap.R`) só atua quando os dados têm a estrutura descrita abaixo. A coorte da DEC-047 não tem essa estrutura, e a análise dela não muda. O pré-registro do `precision-tradeoff` adota a emenda (D3).

## Problema

O modelo do plano (§5) é `log(T) ~ estratégia × carga + (1 | bloco) + (1 | bloco:sessão)`. Ele supõe sessões dentro do bloco, como na campanha v2, em que as sessões cortavam a ordem de execução. Com `design.blocks: atomic`, que o `precision-tradeoff` adota (DEC-065), cada bloco cabe inteiro numa sessão, e uma sessão contém vários blocos. O bloco fica dentro da sessão, e `(1 | bloco:sessão)` degenera em `(1 | bloco)`.

Interceptos de sessão se cancelam nos contrastes dentro do bloco. Uma interação estratégia × sessão, porém, é comum aos blocos da sessão: estado da alocação, clock ou temperatura que afetam estratégias de modo diferente. Tratar esses blocos como independentes estreita os intervalos (pseudorreplicação). A correção que a auditoria sugeriu, `(1 | sessão/bloco)`, só com interceptos, não resolve: em simulação, ela dá a mesma cobertura do modelo atual.

## Especificação

- **Estrutura.** Detectada nos dados de cada nó e aplicação: `blocos_na_sessao` (cada bloco numa sessão, alguma sessão com vários blocos), `uma_sessao_por_bloco` ou `sessoes_no_bloco`. Só a primeira muda de tratamento.
- **Modelo.** `log(T) ~ célula + (1 | sessão) + (1 | sessão:célula) + (1 | sessão:bloco)`, ajustado com `nlme::lme`, REML. A sessão tem intercepto e interação com variância única (`pdBlocked(pdIdent(~1), pdIdent(~0 + célula))`), e o bloco fica aninhado.
- **Graus de liberdade.** Os contrastes entre células usam os gl da interação sessão × célula, (combinações observadas − sessões − células + 1), que é (J − 1)(C − 1) na tabela completa. É o termo de erro dos contrastes quando as sessões são as unidades. Com os gl do resíduo, a cobertura cai para 0,83 com 3 sessões e 2 células.
- **Robustez.** O bootstrap passa a reamostrar sessões inteiras. Com 5 sessões ou menos, o percentil cobre de 78% a 83% e serve só de verificação.
- **Réplicas (§7).** Com J sessões de K blocos, um contraste dentro do bloco tem `Var = 2(σ²_sessão×célula / J + σ²_res / (J·K))`. Blocos extras numa sessão só reduzem o termo residual; a interação exige mais sessões. O piloto R5 estima as duas componentes com ao menos três sessões, e a tabela `regra_sessoes` da análise converte a meta de 0,5% no par (J, K).

## Evidência

Simulação com σ de sessão 0,006, bloco 0,003, interação 0,003 e resíduo 0,003 (log), 3 estratégias × 2 cargas, 400 conjuntos por arranjo (erro de Monte Carlo ≈ ±1,1%). Script: `tests/analysis/factorial_session_coverage.R`.

| Arranjo (sessões × blocos) | Modelo da emenda | Bootstrap por sessão | Modelo atual | Bootstrap atual por bloco |
|---|---|---|---|---|
| 5 × 3 | 94,5% | 83,0% | 79,8% | 75,5% |
| 3 × 5 | 95,0% | 78,0% | 73,3% | 68,3% |
| 8 × 2 | 95,5% | 89,0% | 89,5% | 83,8% |

A regra de sessões prevê o erro-padrão do contraste: 0,00219 contra 0,00218 observados com 5 × 3, e 0,00268 contra 0,00260 com 3 × 5. As componentes estimadas recuperam as verdadeiras (cerca de 0,0029 contra 0,003). Sem interação, os dois modelos cobrem 94–96%.

## Correção ligada

O plano (§1) citava o ponto de operação de tupi5 e grace1 da DEC-041. A coorte da DEC-047 rodou na tupi6 e na grace2, e cada sessão registra a própria trava (`gpu_lock_mhz`). A emenda aprovada passou o §1 a ler o ponto de operação na trava registrada de cada nó.
