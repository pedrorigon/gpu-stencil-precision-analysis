# Validações

**[DEC-080]** Desenvolvimento, validação e experimentação científica são fases distintas. Uma validação verifica se uma implementação, ferramenta, protocolo ou ambiente serve ao propósito declarado, com critério de aceitação definido antes da coleta. As medições de uma validação são diagnósticas, mesmo quando medem tempo, tráfego ou erro em GPU. Elas podem motivar hipóteses, mas não servem de evidência para as afirmações do artigo. Os experimentos científicos ficam em [experiments/](../experiments/README.md).

| Código | Validação | Finalidade | Linhas |
|---|---|---|---:|
| V01 | [publication-smoke/](publication-smoke/experiment.json) | Construção leve, calibração, recibos, checkpoints e retomada | 4 |
| V02 | [native-stencil-smoke/](native-stencil-smoke/experiment.json) | Build e CTest completos, uma réplica atômica com matriz de tratamentos em tamanho real, FP64 e métricas | 18 |
| V03 | [grid5000-smoke/](grid5000-smoke/README.md) | Implantação OAR e pilha de execução em Lille | 4 |
| V04 | [controller-overhead/](controller-overhead/README.md) | Overhead de instrumentação, controlador e checkpoints com comparação bloqueada | Depende do desenho |
| V05 | [precision-e2-horizontal/](precision-e2-horizontal/index.qmd) | Estimativa de discretização no refinamento horizontal, com oráculo analítico | 1 |
| V06 | [precision-e2-temporal/](precision-e2-temporal/index.qmd) | Protocolo de refinamento temporal dos dois solvers | 2 |
| V07 | [precision-e1a-fields/](precision-e1a-fields/index.qmd) | Triagem de adequação nas cargas âncora para selecionar políticas | 23 |
| V08 | [precision-e4a-increments/](precision-e4a-increments/index.qmd) | Sonda de perda de incrementos na soma e na escrita | 40 |
| V09 | [precision-e6a-profile/](precision-e6a-profile/index.qmd) | Harness de contadores Nsight, replay e controle de organização | 10 |
| V06b | [precision-e2-temporal-dt8/](precision-e2-temporal-dt8/protocolo.qmd) | Quarto nível temporal (`dt/8`) para o modelo de dois termos do Fletcher (DEC-082) | 1 |
| V11b | [block-shape-tuning/](block-shape-tuning/protocolo.qmd) | Forma de bloco por GPU para todas as estratégias dos X, nas âncoras e sob o orçamento (DEC-083) | 162 |
| V12 | [power-budget-smoke/](power-budget-smoke/README.md) | Bloco do V02 sob o regime de orçamento de potência da calibração (DEC-081, proposta) | 18 |
| V13 | [precision-replication-pilot/](precision-replication-pilot/README.md) | Piloto de variância para dimensionar o X6, sob a trava pareada | 108 |

As demais validações do plano (V10–V12 e V14–V19) cobrem Tensor Cores, baselines, controles de clock, energia, corretude por GPU, custódia, HPCAtlas e os alvos Grace e H200. O [índice](index.qmd) é o site Quarto das validações e o [acompanhamento](../docs/13-acompanhamento-paper1.md) registra o estado de cada uma.

O [protocolo integrado de campo](field-acceptance.md) governa as alocações PCAD. Os perfis em `_config/` publicam as validações no PCAD e no Grid'5000 em `.reprohpc/validations/raw`. Localmente, os smokes V01–V03 mantêm brutos e resultados em `.reprohpc/validations/`. As validações V05–V13 guardam brutos em `raw-output/`, fora do Git e em duas cópias verificadas, e os derivados versionados em `results/`. O mapa [relocations.json](relocations.json) liga os caminhos congelados pelas execuções anteriores à DEC-080 aos atuais, e o `analysis/finalize.py` usa esse mapa para verificar o conteúdo contra a revisão congelada.

Para rodar validações registradas numa alocação Slurm já existente, `_tools/existing-allocation-step.sh` congela a revisão, confere os hashes do bundle, do worker e do intérprete e executa a definição com o orçamento compilado por `_tools/compile_existing_allocation.py`. O `reprohpc queue` encadeia esses passos a partir do próprio nó alocado, sem processo persistente no nó de acesso e sem depender do controlador local. [Contrato da fila](../reprohpc/docs/contract.md#queued-steps-in-an-existing-allocation) Use `queue start --after` para encadear uma fila depois de outra na mesma alocação.

Com `--rehearsal`, o mesmo passo ensaia uma validação em rascunho ou operacional antes de uma campanha, como o R5 ou o smoke nativo sob a trava pareada. O ensaio publica só em `rehearsal-raw/` no diretório da etapa. Seus recibos e seu registro de clocks nunca valem como a validação.

Os perfis de `_config/` enviam o estudo como um bundle Git a partir de `bundle_base`. O ReproHPC limita esse bundle a 1 MB. Quando as edições versionadas o aproximarem do limite, acrescente um commit recente ao ramo `paper1-bundle-base` dos checkouts do PCAD e de Lille e avance `bundle_base` para ele nos perfis. Não altere o HEAD nem a árvore desses checkouts. A base atual é `fafd49f`.

Os passos técnicos de V11 e V12 também ficam em `_tools/`. São eles as triagens de forma de bloco do HotSpot3D (`hotspot-block-shape-triage.sh`, com os bytes que rodaram em `841694.26`) e do Fletcher (`fletcher-block-shape-triage.sh`), analisadas pelos respectivos `.R`, além de `clock-probe-state-check.sh`, que confere as sondas de clock sem campos finais, e `paired-lock-check.sh`, que confere a trava pareada. `power-budget-compare.py` tabela o mesmo bloco sob a trava fixa e sob o orçamento de potência (V12, DEC-081). Os dois fixam alocação, nó, binários e entradas por SHA-256 e guardam o manifesto da saída.
