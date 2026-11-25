# Validação de campo da revisão integrada: submissões de 25/11

**[VALIDADO] Desfecho das submissões anteriores.** Em 25/11/2026, às 00h55 BRT (03h55 UTC), o Slurm aceitou a cadeia de dois jobs na Tupi. A tentativa de submissão da Grace perdeu a conexão durante o `sbatch`. A consulta posterior ao PCAD confirmou a falha da primeira sessão da Tupi e o encerramento da segunda sem coleta. A busca pelo rótulo da Grace em `squeue` e `sacct` não encontrou job. [DEC-070](../../docs/06-decisoes-e-pendencias.md#dec-070--validação-consolidada-no-pcad-após-p2-e-p3) · [Registro anterior](EXP-20261124-02-reprohpc-consolidated-validation.md)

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

## Resultado da revisão anterior

- **840490**, `tupi1`, Slurm `FAILED` (1:0). O recibo da sessão 0001 registra 102 arquivos e SHA-256 de manifesto `4cc0ef9cf2bb55afadf3e54f738aa9eb406bf3d928045c0a0bed3622f894100c`. A sessão isolou o controlador, preparou os artefatos e terminou com zero linhas aceitas por falta de trava de GPU verificada. O controle do PCAD reprovou os pares com memória em 10.501 MHz por exceder a faixa aceita pelo helper (100–4.000 MHz). Nas tentativas só com graphics clock, as amostras sob carga continuaram em 2.535 MHz enquanto o pedido variava de 2.505 a 2.445 MHz. A causa dessa falta de alteração não foi demonstrada. A cópia local integral do recibo e dos artefatos segue pendente.
- **840491**, `tupi1`, Slurm `COMPLETED` (0:0), estado ReproHPC `chain_skipped`. A guarda do sucessor impediu a coleta porque a primeira sessão não publicou progresso retomável.
- **Grace.** A busca pelo rótulo exato da sessão 0001 desde 24/11 no `sacct` e a consulta em `squeue` retornaram vazias. O ledger local conserva a submissão na situação original.

O recibo antigo pode ser copiado com `reprohpc experiment fetch validations/publication-smoke --target tupi --deployment sites/deployment/pcad.json --from "$PCAD_SSH_ALIAS" --execution "$OLD_EXECUTION"`. O perfil científico nessa chamada aponta para o caminho histórico no PCAD, e o destino local vem da definição de validação. Para novas validações use `sites/deployment/pcad-validation.json`.

## Plano da validação final (uma alocação)

**[PENDENTE] Autorização explícita para executar.** Usar uma alocação exclusiva, uma GPU e o limite `MaxWall` da QoS `short`. Selecionar o nó elegível de Tupi ou Grace com a menor liberação prevista, consultada no Slurm na ocasião. Conferir previamente se a política de clock do nó permite os controles do protocolo, à luz da falha anterior. Se o controle exigido falhar novamente, registrar o desfecho e encerrar a validação dessa revisão. A alocação cobre comandos `--mode allocation` no nó.

No controlador, reproduzir os dois desenhos e conferir os planos de 4 e 18 linhas com o [perfil de validação](../../sites/deployment/pcad-validation.json). Registrar a revisão do estudo, o gitlink e o SHA-256 do worker de `nix develop .#controller`. No nó, usar um checkout dessa revisão, o `reprohpc.pyz` com o SHA-256 conferido e o CPython fixado para a arquitetura. Conferir o tarball do intérprete com `worker_python_archive_sha256`, extrair em scratch do nó e conferir `worker_python_sha256` em [sites/targets](../../sites/targets). A imagem é conferida pelo runtime. Todas as compilações e execuções ocorrem no nó.

| Passo | Comando (resumo) | O que valida em campo |
|---|---|---|
| 1 | `validations/publication-smoke`, sessão 0001, duas linhas | Teste dos binários na imagem, controles `pcad`, calibração com registro, NVML e RAPL, checkpoints, publicação, `worker_cpu_s`, `trials_sha256`, revisão das definições, alvos com `extends` |
| 2 | `reprohpc run --resume --state ESTADO`, sessão 0002 | Retomada na mesma alocação com `placement: pinned` e artefatos preparados reaproveitados |
| 3 | `validations/publication-smoke`, novo estado, primeira sessão e retomada | Reverificação da trava registrada. Publicações da nova execução preservadas |
| 4 | `validations/native-stencil-smoke --allow-draft` | CTest do build completo, camada nativa em GPU, um bloco atômico de 18 linhas, referências FP64, desfechos tipados e extrator de métricas com `reason`. O protocolo identifica a evidência como técnica |
| 5 | Na estação: `experiment fetch`, `experiment analyze … --require-clean` | Recibos conferidos na chegada; `reconciliation.csv`, `attempt_id`, `gpu_uuid`, `reason` e índice com sessões e jobs em dados reais; `analysis.json` schema 3 |

Os comandos no nó usam o intérprete e o worker conferidos. `STATE` é a raiz do estado dessa validação no armazenamento de trabalho. A primeira sessão do smoke retorna 1 quando alcança seu limite de duas linhas. Só retome após confirmar `state: incomplete`, `stop_reason: session_limit` e duas linhas no relatório publicado.

```bash
rh() { "$WORKER_PYTHON" "$WORKER" "$@"; }
profile=sites/deployment/pcad-validation.json
rh experiment run validations/publication-smoke --target "$TARGET" --node "$NODE" \
  --deployment "$profile" --mode allocation --state "$STATE/publication"
rh run --resume --state "$STATE/publication"
# Repetir as duas chamadas com outro estado para verificar o reuso do registro da trava.
rh experiment run validations/native-stencil-smoke --target "$TARGET" --node "$NODE" \
  --deployment "$profile" --mode allocation --state "$STATE/native" --allow-draft
```

**Aceite.** Verificar todos os recibos e os estados no ledger. Conferir criação e reverificação da trava, CPU do controlador, isolamento, controles de host restaurados com releitura e o estado declarado dos controles de GPU delegados ao Slurm. O smoke nativo deve publicar as 18 linhas aceitas ou com desfecho tipado, medir acurácia quando elegível e reconciliar toda linha com o resultado ou o motivo. Conferir os SHA-256 do intérprete e do worker, de cada recibo e das análises. Guardar as evidências no layout de validação.

Uma alocação mede a cobertura da família selecionada. Cadeias entre jobs, recuperação em outra alocação, a segunda família, multinó, leases entre hosts e Grid'5000 mantêm a evidência local. O [piloto R5](../../experiments/precision-replication-pilot/README.md) e o piloto de overhead precisam de alocações próprias e autorização posterior.
