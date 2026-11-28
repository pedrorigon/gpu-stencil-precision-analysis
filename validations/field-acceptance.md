# Aceite de campo da integração PCAD

**[PENDENTE]** O aceite de campo e o piloto R5 estão autorizados pela DEC-079, na ordem dos critérios de prontidão. Usar uma alocação exclusiva com uma GPU em Tupi ou Grace, escolhida pela liberação prevista entre os nós elegíveis. Conferir limite da QoS e a verificação da trava sob carga. Diagnosticar helper, tabela de clocks do driver e readback antes de aceitar uma linha científica.

## Preparação

Reproduzir o desenho de 18 linhas, conferir os planos dos dois smokes, registrar a revisão limpa do estudo, o gitlink, SHA-256 do worker, artefato de imagem e intérprete da arquitetura. Verificar esses hashes no nó. Usar os comandos de alocação do ReproHPC com [perfil PCAD de validação](_config/pcad.json). [Contrato operacional](../docs/reprohpc-integration.md)

O registro de calibração de um smoke vincula a trava às condições da GPU, incluindo
driver e limite de potência. Se a preparação revelar outro limite, manter os recibos
anteriores e usar uma nova área de publicação técnica para calibrar o nó selecionado.
Registrar o perfil de implantação utilizado e verificar os dois clocks no novo recibo.

O `MaxWall` da QoS `short` consultado no Slurm em 27/11/2026 foi 4 horas.
Nas chamadas em uma alocação existente, um manifesto sem duração explícita chega
ao worker com o limite padrão de 600 s. Essa configuração do worker produziu as
interrupções em `841694.13` e `841694.24`.

Calcular o orçamento do smoke nativo a partir da compilação, calibração, coleta do
bloco inteiro e publicação. O passo `841694.17` gastou 1.481 s no preparo e publicou
2,49 GB de evidências, dos quais 2,44 GB eram estados finais das sondas de clock.
O bloco projetado exigia 2.160 s de coleta e 2.513 s
de reserva de publicação. As execuções técnicas na alocação existente podem congelar
seu próprio orçamento sem mudar as 18 linhas ou as taxas conservadoras de I/O.
Registrar `publication_budget.last_decision`, inclusive se a sessão parar sem ensaios.

| Passo | Ação | Aceite |
|---|---|---|
| 1 | `publication-smoke` | Preparo e testes leves, políticas PCAD, calibração, NVML e RAPL conforme o alvo, checkpoint, recibo, isolamento do controlador |
| 2 | Retomar o mesmo estado na alocação | Preparação restaurada e mesmo plano e nó. No alvo que limita a sessão a duas linhas, exigir `incomplete` com `session_limit` antes da retomada |
| 3 | Repetir com estado próprio | A trava registrada é reverificada e as publicações têm identidades distintas |
| 4 | `native-stencil-smoke` | CTest da matriz, 18 ensaios em bloco atômico, FP64, desfechos tipados e extrator com motivo para métricas ausentes |
| 5 | Buscar e derivar localmente | Conferir recibos, `reconciliation.csv`, `attempt_id`, `gpu_uuid`, `reason`, nós, jobs e proveniência da análise |

```bash
rh() { "$WORKER_PYTHON" "$WORKER" "$@"; }
profile=validations/_config/pcad.json
rh experiment run validations/publication-smoke --target "$TARGET" --node "$NODE" \
  --deployment "$profile" --mode allocation --state "$STATE/publication"
rh run --resume --state "$STATE/publication"
rh experiment run validations/native-stencil-smoke --target "$TARGET" --node "$NODE" \
  --deployment "$profile" --mode allocation --state "$STATE/native" --allow-draft
```

Registre a restauração dos controles, os SHA-256 e as lacunas. Se um controle obrigatório falhar, preserve o diagnóstico e encerre o aceite daquela sessão. O aceite cobre o alvo e os caminhos medidos. O R5 começa após o aceite dos controles previstos no protocolo e a verificação do pipeline de análise. [Protocolo R5](../experiments/precision-replication-pilot/README.md) · [DEC-079](../docs/06-decisoes-e-pendencias.md)
