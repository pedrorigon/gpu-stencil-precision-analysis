# Piloto R5 para dimensionar as réplicas

**[PROPOSTA] Preparado para depois da validação de campo.** A decisão D4 usa pelo menos três alocações no mesmo nó para estimar as variâncias da interação sessão × célula e do resíduo por aplicação. O piloto usa as mesmas 18 células, controles, runtime e região medida de dois segundos do rascunho confirmatório. A semente do piloto é `20261202`. O desenho inicial tem seis blocos atômicos e até dois blocos por alocação, totalizando 108 linhas por alvo. A análise de dimensionamento usa a meta relativa de 0,5% para a meia-largura do IC de 95%. [Pré-registro, D4](../../research-logbook/experiments/EXP-20261125-02-precision-tradeoff-prereg.md) · [Modelo aprovado](../../docs/09-emenda-blocos-atomicos.md)

## Preparação no controlador

```bash
nix develop .#controller
pilot=experiments/precision-replication-pilot
profile=sites/deployment/pcad.json
reprohpc experiment design "$pilot"
reprohpc experiment plan "$pilot" --deployment "$profile" --target "$TARGET" --node "$NODE" --estimate
```

Quando houver recibos do smoke nativo na mesma família, repetir a estimativa com `--from-run "$NATIVE_SMOKE_RUN"`. O tempo de ensaio estimado precisa deixar margem para preparo, calibração e publicação. Fixar `TARGET` e `NODE` antes da coleta. Depois da autorização específica para o piloto, uma execução usa esse nó, com `--allow-draft --chain 3` e estado próprio. A cadeia inicia a alocação seguinte depois da publicação verificada da anterior. Se uma alocação não completar dois blocos, ou se as linhas elegíveis não sustentarem o ajuste, registrar o motivo e revisar o dimensionamento antes de fixar as réplicas. O piloto permanece exploratório e fora do arquivo LFS.

```bash
reprohpc experiment run "$pilot" --target "$TARGET" --node "$NODE" --deployment "$profile" \
  --scheduler-host "$PCAD_SSH_ALIAS" --worker "$REPROHPC_WORKER" --embed-worker \
  --allow-draft --chain 3 --state "$PILOT_STATE"
```

## Aceite após a coleta

1. Conferir os recibos de cada alocação, os blocos completos e as linhas elegíveis. O ajuste de cada aplicação requer pelo menos três alocações distintas com dois blocos elegíveis por alocação, no mesmo nó e com a mesma trava documentada. Preservar as tentativas e desfechos tipados.
2. Consolidar a execução verificada com `python3 analysis/factorial/consolidate_reprohpc.py "$PILOT_RUN" --include-validation --into "$PILOT_INPUT"`.
3. Gerar QA e dimensionamento com `Rscript analysis/factorial/run_analysis.R --input "$PILOT_INPUT" --output "$PILOT_RESULTS" --id sizing --replicate-rule-only --no-figures`. Conferir `modelo_ajustes.csv`, `modelo_componentes_variancia.csv` e `regra_sessoes.csv`. Exigir `sessao_interacao` e estimativas utilizáveis para cada aplicação. Usar o resultado para calcular a duração das combinações de sessões e blocos que atinjam a meta.
4. Registrar J, K, semente e justificativa frente às 20 execuções da Etapa 1 antes de congelar o desenho confirmatório. [Plano de análise](../../docs/09-plano-de-analise.md)
