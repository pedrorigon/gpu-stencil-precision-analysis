# Diário de bordo da pesquisa

Este diário registra a trajetória experimental do estudo de precisão no Fletcher e no
HotSpot3D. O [plano de execução](../docs/11-plano-execucao-pesquisa.md) fixa as fases,
dependências e critérios gerais. Aqui, cada registro liga a pergunta ao protocolo da
execução, à evidência e à decisão que ela sustentou.

## Índice cronológico

Os IDs usam `EXP-AAAAMMDD-NN`, com a data de início do trabalho documentado e a sequência
naquele dia. Uma campanha de vários dias conserva o ID. A data de cada execução e o
fuso constam dos registros de coleta. Os primeiros registros são uma recuperação dos
marcos documentados, com os pré-registros identificados quando disponíveis.

| ID | Registro | Situação observada | Encadeamento |
|---|---|---|---|
| EXP-20261031-01 | [Baselines e regressões](experiments/EXP-20261031-01-baselines.md) | [VALIDADO] Corretude e ambiente, retrospectivo | DEC-003/004/018 → estudo padronizado |
| EXP-20261108-01 | [Primeiro estudo padronizado e propagação](experiments/EXP-20261108-01-estudo-padronizado.md) | Coletado, resultados preliminares | DEC-021/028/029 → desenho v2 |
| EXP-20261112-01 | [Validação de estratégias em Ada](experiments/EXP-20261112-01-validacao-estrategias.qmd) | [VALIDADO] 2.560 linhas válidas em dois nós | DEC-045 → critérios da DEC-046 e hipóteses do artigo |
| EXP-20261113-01 | [Conferência do critério e do domínio](experiments/EXP-20261113-01-criterio-dominio.md) | [VALIDADO] Job 837807, seis tratamentos | DEC-046 → campanha DEC-047 |
| EXP-20261116-01 | [Fatorial completo d285fc3](experiments/EXP-20261116-01-fatorial-d285fc3.md) | Em coleta na última consulta, em 17/11. Estado e custódia dos brutos não verificados desde então ([campanhas](../docs/campanhas.md)) | DEC-047 → análise do fatorial histórico |
| EXP-20261116-02 | [Versões dos kernels Tensor Core](experiments/EXP-20261116-02-kernels-tensor-core.md) | Evidência parcial na Tupi. Grace pendente | DEC-048 → seleção de versões e E8 |
| EXP-20261117-01 | [Refinamento FP64 e adequação](experiments/EXP-20261117-01-refinamento-dec050.md) | Reanálise local verificada. Job 838455 interrompido por falha de serialização | DEC-050 → R1, seleção R2 e E2 |
| EXP-20261117-02 | [ReproHPC migration validation](experiments/EXP-20261117-02-reprohpc-migration.md) | Grace archive verified. GPU exclusivity failed on all eight trials. Tupi queued | DEC-051 |
| EXP-20261118-01 | [Flag-driven execution and runtime validation](experiments/EXP-20261118-01-reprohpc-runtime.md) | Both PCAD jobs ended with zero accepted rows | DEC-052 |
| EXP-20261118-02 | [ReproHPC PCAD follow-up](experiments/EXP-20261118-02-reprohpc-field-followup.md) | Tupi continued with four verified rows. Grace queued | DEC-053 to DEC-055 |
| EXP-20261118-03 | [Verified result publication and workstation diagnostics](experiments/EXP-20261118-03-reprohpc-publication.md) | Job 838591 on grace2 ended with zero accepted rows (collector clock check), fixed with a regression test | Phase 0 |
| EXP-20261118-04 | [Phase 0 acceptance on tupi4](experiments/EXP-20261118-04-reprohpc-phase0-acceptance.md) | [VALIDADO] Jobs 838710 and 838717 completed four rows; commit points with hard links (DEC-061) | Phase 0 accepted |
| EXP-20261118-05 | [Telemetry overhead A/B](experiments/EXP-20261118-05-telemetry-overhead.md) | [VALIDADO] Registered; 0.5 s telemetry equivalent within ±1% on tupi5 | DEC-063 |
| EXP-20261124-01 | [Smoke da fase 2 no PCAD](experiments/EXP-20261124-01-reprohpc-phase2-smoke.md) | Jobs 840398 e 840399 cancelados antes de obter nó | DEC-064 → DEC-070 |
| EXP-20261124-02 | [Validação consolidada do ReproHPC](experiments/EXP-20261124-02-reprohpc-consolidated-validation.md) | [PENDENTE] Verificação local concluída. Jobs 840484 e 840485 cancelados antes de obter nó; nova submissão após a implementação | DEC-070 e DEC-071 |
| EXP-20261125-01 | [Validação de campo: submissões de 25/11](experiments/EXP-20261125-01-reprohpc-field-validation.md) | [PENDENTE] Tupi: jobs 840490 → 840491 aceitos. Grace: aceitação desconhecida (SSH). PCAD inacessível desde então. Plano da validação final numa alocação | DEC-070, DEC-075 |
| EXP-20261125-02 | [Pré-registro do `precision-tradeoff`](experiments/EXP-20261125-02-precision-tradeoff-prereg.md) | Decisões D1 a D8 aprovadas (DEC-075); registro após o piloto R5 | P0.4 → registro do experimento |

## Como registrar um experimento

1. Copie o [modelo Quarto](templates/experimento.qmd) para `experiments/`. Use Markdown quando a
   evidência estiver em scripts e artefatos externos. Escolha o ID e acrescente o registro ao índice.
2. **Antes da execução**, fixe a seção de pré-registro numa revisão identificada. Inclua motivação,
   hipóteses, expectativas, alternativas falseáveis, fatores, desenho, sementes, controles, métricas,
   elegibilidade e critérios. Aponte os experimentos que sustentaram essas escolhas.
3. **Durante a coleta**, guarde os IDs de sessão, tentativas, hashes, binários, entradas, clocks,
   falhas, condições do hardware e localização dos manifests. Mudanças de protocolo ganham um
   registro datado, com o motivo, a revisão e as linhas atingidas.
4. **Depois da coleta**, verifique a integridade e execute a análise a partir dos dados preservados.
   Registre quantas linhas entraram, qual regra foi aplicada, os artefatos derivados e sua
   proveniência. Termine com interpretação, limitações, situação de cada hipótese e decisão
   para o próximo experimento. Use `indeterminada` quando a evidência for insuficiente.

Em registros retrospectivos, indique a fonte datada das expectativas que já existiam.
Quando a formulação prévia estiver indisponível, use essa indicação e mantenha as leituras
posteriores na seção de interpretação. A aprovação humana e seu escopo são registrados
ao fechar o experimento.

## Artefatos e reprodução

O repositório mantém desenho, código da análise, versão do ambiente e registros textuais.
Dados brutos e derivados ficam em suas áreas próprias (`results/raw/` e `results/processed/`,
ou no acervo da campanha), com os caminhos e SHA-256 citados no registro. Jobs pendentes
podem ter logs de submissão, desenho e critérios definidos. Suas seções de resultados
aguardam evidência.

A configuração Quarto usa `research-logbook/` como diretório de execução. Os scripts em
`R/` leem artefatos declarados e usam `readr`, `dplyr` e `ggplot2`. A análise original de
cada campanha continua no código da sua revisão. Use `nix develop` para as dependências
R fixadas do projeto e registre a versão do R e do Quarto usados na renderização.

O caderno de 12/11 reproduz tabelas e figura a partir de `estrategias.csv` com SHA-256
conferido. Na raiz do repositório, indique a cópia preservada em `STENCIL_VALIDATION_TABLE`.

```bash
export STENCIL_VALIDATION_TABLE="/caminho/para/cc3ece1-strategy-validation-20261112T223000Z/estrategias.csv"
quarto render research-logbook
```

Os HTMLs são gerados ao lado dos arquivos `.qmd`, com links relativos para o repositório.
Um caderno sem os dados locais mostra a proveniência, as evidências registradas e o caminho
necessário para reproduzir seus resultados. O relatório do artigo e seus artefatos finais
ganharão links neste índice quando R8 for concluída.
