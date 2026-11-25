# Integração com o ReproHPC

O submódulo `reprohpc/` fixa o framework em `v0.4.0`. Ele gerencia a alocação Slurm/OAR, instancia o ambiente, produz o plano congelado, calibra e verifica controles, supervisiona os ensaios, restaura a preparação e publica recibos. Os alvos do estudo expressam escolhas de projeto, como imagem, intérprete, política de I/O e armazenamento. [Contrato ReproHPC](../reprohpc/docs/contract.md) · [Manifestos do estudo](../experiments/README.md)

## Validação local e preparação de campo

```bash
git submodule update --init
nix develop .#controller
reprohpc experiment design experiments/precision-tradeoff
reprohpc experiment validate experiments/precision-tradeoff --deployment experiments/_config/pcad.json
reprohpc experiment plan experiments/precision-tradeoff --target tupi --deployment experiments/_config/pcad.json
```

A compilação do plano para uso científico requer a revisão que contém todos os arquivos congelados. Em desenvolvimento, `--allow-unrevisioned-stage` permite verificar as definições modificadas e identifica a origem como árvore de trabalho. O `controller` tem Python, R e Quarto. O build CUDA e CTest usam `.#node` ou a imagem correspondente do projeto, em Linux. [Build CUDA](cuda-build.md)

Quando houver autorização de campo, siga [o protocolo integrado](../validations/field-acceptance.md). Os smokes estão em `validations/` e escrevem em `.reprohpc/validations/`. O piloto e o confirmatório ficam em `experiments/`. Cada ensaio compara o binário usado com a preparação verificada. O framework mantém o plano, controles, telemetria, checkpoints e registros de falha enquanto a aplicação grava tempos, medidas de acurácia e artefatos.

## Verificar e analisar

```bash
reprohpc experiment fetch "$EXPERIMENT" --target "$TARGET" --execution "$EXECUTION_ID" --deployment "$PROFILE" --from "$SSH_ALIAS"
reprohpc results "$RUN" --inventory
reprohpc experiment analyze "$EXPERIMENT" --run "$RUN" --analysis diagnostics
python3 analysis/finalize.py "$EXPERIMENT" --run "$RUN"
```

O ReproHPC confere os recibos e o extrator congelado. A análise `diagnostics` produz observações, tentativas, sessões e reconciliação por ensaio. O exportador `factorial-input` mantém as tentativas nativas e cada linha prevista. O fechamento do diário usa uma ou mais execuções específicas e produz uma síntese em `experiments-results/<experimento>/analyses/`. [Diário](../lab-notebook/README.md) · [Plano estatístico](09-plano-de-analise.md)
