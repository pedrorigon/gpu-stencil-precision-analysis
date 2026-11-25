# Validação de campo da revisão integrada: submissões de 25/11

**[PENDENTE] Estado desconhecido.** Em 25/11/2026, às 00h55 BRT (03h55 UTC), a validação de campo da DEC-070 foi submetida ao PCAD com o `publication-smoke`: uma cadeia de duas sessões na Tupi e um job na Grace. O Slurm aceitou os dois jobs da Tupi. A submissão da Grace perdeu a conexão SSH durante o `sbatch` e ficou registrada com aceitação desconhecida. Depois disso o PCAD ficou inacessível, e nenhum estado posterior foi consultado. Este registro guarda o que se sabe pelos artefatos locais e o procedimento para resolver as duas submissões. [DEC-070](../../docs/06-decisoes-e-pendencias.md#dec-070--validação-consolidada-no-pcad-após-p2-e-p3) · [Registro anterior](EXP-20261124-02-reprohpc-consolidated-validation.md)

## Identidades

| Item | Valor |
|---|---|
| Experimento | `experiments/publication-smoke`, 4 linhas, plano CSV `64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285` nos dois alvos |
| Revisão do estudo | `1a0efdf`, o commit anterior ao `8dae3e2` (só documentação) |
| Revisão do ReproHPC | `ab92add` (0.3.0, sem tag) |
| SHA-256 do worker embutido | `591bba334f985ae2120157298cf74b7a356bbfc0cb5a4723e54881dcb61c504d` |
| Tupi | execução `42d7e2dc39b643d8a1654f545f231b20`, experimento `4f79bd70…`, nó fixado `tupi1`, `rows_per_session` 2 |
| Grace | execução `882e36ec6224411d89f9f1d88221ba82`, experimento `3de77214…`, nó escolhido pelo Slurm |

## Submissões

| Alvo | Sessão | Job | Estado no ledger | Registro |
|---|---|---|---|---|
| Tupi | 0001 | `840490` | `accepted` às 03h55m50s UTC | — |
| Tupi | 0002 | `840491` | `accepted` às 03h55m55s UTC, com `--dependency=afternotok:840490` | mede só depois da publicação verificada da sessão 0001 |
| Grace | 0001 | desconhecido | `unknown` às 03h56m08s UTC, rótulo `rh-882e36ec6224411d89f9f1d88221ba82-0001` | `ssh: connect to host gppd-hpc.inf.ufrgs.br port 22: Connection timed out` |

O cliente SSH da estação também avisou que a opção `gssapiauthentication` da linha 53 de `/etc/ssh/ssh_config` não é suportada. O aviso não impede a conexão, mas convém confirmar se ele vem do OpenSSH do Nix lendo a configuração do sistema.

Os artefatos ficam fora do Git em `results/tmp/final-validation-20261125/`:

| Arquivo | SHA-256 |
|---|---|
| `tupi/ledger.json` | `182fd73ecb7d0c6294612984d023b3382d3afa9ec5a6a5b8524394e010b5433e` |
| `grace/ledger.json` | `ea05daa2383ccf8724f2007937180dd9514aac10501824ff945c0252130ade16` |
| `tupi-submission.json` | `59fc0f34965aa31fbba66e195aff174926d9ee15631ffa0ccd1a90cc69dc85d4` |
| `grace-submission.err` | `77cca986d110cd4a934daebb1103115b55ffc2252a15a63c9bc527da0475418f` |

O retrato da fila tirado antes da submissão (`queue-before-submission.txt`) não é reproduzido aqui porque lista jobs de outros usuários.

## Procedimento quando o PCAD voltar

1. Consultar o estado sem carga no frontend: `reprohpc status --state results/tmp/final-validation-20261125/tupi` e o mesmo para a Grace. Conferir `840490` e `840491` no `sacct`.
2. Grace: `reprohpc reconcile --state results/tmp/final-validation-20261125/grace` adota o job visível com o rótulo acima. Se o `sacct` e o `squeue` confirmarem que não há job, registrar a ausência com `--confirm-no-job`.
3. Para cada job concluído: `reprohpc experiment fetch experiments/publication-smoke --target T` e conferir os recibos na chegada. Registrar aqui o resultado com os critérios da DEC-070: dois recibos verificados na Tupi (cadeia no mesmo nó), um na Grace, registro da trava criado na primeira execução e reverificado depois, evidência NVML e RAPL, intérprete fixado conferido, controles restaurados com releitura e nenhuma sessão sem publicação.
4. **[DECIDIDO, usuário em 25/11/2026, DEC-075]** Estes jobs ficam como evidência da revisão `ab92add`/`1a0efdf`. A validação de campo passa a valer para a revisão com a implementação do roteiro da auditoria (ReproHPC 0.4.0) e é feita uma vez, ao fim da implementação, numa única alocação.

## Plano da validação final (uma alocação)

**Quando:** depois de terminada a implementação. **Onde:** na família, Tupi ou Grace, cujo nó tiver a liberação prevista mais próxima (`squeue --start` e `sinfo`, consultas só de leitura). **Alocação:** exclusiva, uma GPU, QoS `short` (4 h), com os comandos executados no nó em `--mode allocation`. O estudo chega ao nó pelo bundle de `runtime.bundle_base` até o commit, e o worker vai embutido; nenhum push é necessário.

| Passo | Comando (resumo) | O que valida em campo |
|---|---|---|
| 1 | `publication-smoke`, sessão 0001 (2 linhas no alvo `tupi`; no `grace`, as 4 linhas numa sessão, sem o passo 2) | Build e CTest na imagem, controles `pcad` com restauração, calibração com registro da trava do experimento, NVML e RAPL, checkpoints, publicação, `worker_cpu_s`, `trials_sha256`, definições conferidas pela revisão, alvos com `extends` |
| 2 | `reprohpc run --resume --state ESTADO`, sessão 0002 | Retomada na mesma alocação com `placement: pinned` e artefatos preparados reaproveitados |
| 3 | `publication-smoke`, nova execução | Reverificação da trava registrada, sem nova calibração |
| 4 | `precision-tradeoff --allow-draft` num alvo de validação com `execution.rows_per_session: 18`, acrescentado ao preparar a validação, que roda só o bloco 1 | Camada nativa em GPU, bloco atômico com previsão pelo perfil de E/S, linhas de acurácia do bloco 1 com referência FP64, desfechos tipados, extrator com `reason` em linhas reais. A evidência é exploratória e não entra na análise científica |
| 5 | Na estação: `experiment fetch`, `experiment analyze … --require-clean` | Recibos conferidos na chegada; `reconciliation.csv`, `attempt_id`, `gpu_uuid`, `reason` e índice com sessões e jobs em dados reais; `analysis.json` schema 3 |

**Aceite:** recibos verificados em todas as publicações; trava criada no passo 1 e reverificada no passo 3; controles restaurados com releitura; nenhuma sessão sem publicação; no passo 4, 18 linhas aceitas ou com desfecho tipado e a acurácia só nelas; reconciliação sem linha `attempted` sem motivo.

**Fica só com validação local** (exige mais de uma alocação, outro site ou recursos ausentes): cadeias de dependência entre jobs, recuperação de sessão abandonada em outra alocação, a segunda família de GPU, multinó, leases entre hosts e Grid'5000. O piloto R5 (P0.6) e o piloto de overhead (P1.4) precisam de várias alocações e vêm depois.

**Depois do aceite:** tag `v0.4.0` na revisão validada do ReproHPC (DEC-072, DEC-075).
