# Integração com o ReproHPC

O gitlink de `reprohpc/` fixa a revisão do framework usada pelo estudo. O ReproHPC gerencia a alocação Slurm/OAR, instancia o ambiente, produz o plano congelado, calibra e verifica controles, supervisiona os ensaios, restaura a preparação e publica recibos. Os alvos do estudo expressam escolhas de projeto, como imagem, intérprete, política de I/O e armazenamento. [Contrato ReproHPC](../reprohpc/docs/contract.md) · [Manifestos do estudo](../experiments/README.md)

## Planejamento de alocações

O HPCAtlas é um cliente opcional para descoberta, planejamento e monitoramento.
O ReproHPC gera a prévia, recebe o encaminhamento autorizado e controla a
submissão e a execução científica. O encaminhamento usa um alvo registrado do
experimento. [Contrato de alocação](../reprohpc/docs/allocation-interface.md)

A inicialização do cliente usa a revisão fixada pelo ReproHPC.

```bash
git -C reprohpc submodule update --init --checkout -- hpcatlas
```

## Validação local e preparação de campo

O flake resolve o ReproHPC pelo checkout dos submódulos. A inicialização
recursiva materializa toda a árvore fixada no Git.

```bash
git submodule update --init --recursive --checkout
nix develop .#controller
reprohpc experiment design experiments/precision-tradeoff
reprohpc experiment validate experiments/precision-tradeoff --deployment experiments/_config/pcad.json
reprohpc experiment plan experiments/precision-tradeoff --target tupi --deployment experiments/_config/pcad.json
```

A compilação do plano para uso científico requer a revisão que contém todos os arquivos congelados. Em desenvolvimento, `--allow-unrevisioned-stage` permite verificar as definições modificadas e identifica a origem como árvore de trabalho. O `controller` tem Python, R e Quarto. O build CUDA e CTest usam `.#node` ou a imagem correspondente do projeto, em Linux. [Build CUDA](cuda-build.md)

Quando houver autorização de campo, siga [o protocolo integrado](../validations/field-acceptance.md). Os smokes estão em `validations/` e escrevem em `.reprohpc/validations/`. O piloto e o confirmatório ficam em `experiments/`. Cada ensaio compara o binário usado com a preparação verificada. O framework mantém o plano, controles, telemetria, checkpoints e registros de falha enquanto a aplicação grava tempos, medidas de acurácia e artefatos.

### Controles nas alocações PCAD

O backend planeja `cpufreq-set` por domínio completo de `related_cpus` dentro da afinidade concedida ao passo. A leitura e a restauração registram governor, faixa e, quando aplicável, frequência em userspace. Em `tupi2`, o Slurm concedeu CPUs 0–15, memória NUMA 0 e uma RTX 4090. O driver `acpi-cpufreq` expôs 16 domínios de uma CPU. O modo `performance`, o boost habilitado e o NUMA balancing em 0 foram observados no início do passo 16. A política de NUMA do alvo Grace demanda um nó exclusivo e usa o `sudo -n /sbin/sysctl` documentado, com leitura do valor inicial e restauração explícita. A verificação em campo de Grace depende da respectiva alocação. [CPU PCAD](https://gppd-hpc.inf.ufrgs.br/#orge0a2d96) · [NUMA PCAD](https://gppd-hpc.inf.ufrgs.br/#org793e09a)

O `gpu_control` atua no nó, sem índice NVIDIA. O backend exige uma única GPU física identificada pelo mesmo UUID da alocação. O wrapper seleciona a interface conforme o driver, e a trava gráfica isolada requer driver ≥ 530. O `gpu_powerlimit` recebe um índice NVIDIA conferido por UUID. Em `tupi2`, `SLURM_STEP_GPUS=0`, `CUDA_VISIBLE_DEVICES=0`, índice NVIDIA 0 e minor Linux 0 coincidiam no dispositivo observado, no barramento `0000:01:00.0`. O NVIDIA 590.44.01 reportou 150–510 W e 450 W como padrão e limite em vigor. O `gpu_powerlimit` desse nó pertence a `root:tupi` e retornou `Permission denied` ao consultar a ajuda com a conta do estudo. O limite de potência permaneceu em 450 W durante o diagnóstico. [Wrappers PCAD](https://gppd-hpc.inf.ufrgs.br/#orgda34438) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

| Memória anunciada em `tupi2` (MHz) | Extremos gráficos nos pares do driver (MHz) | Pares distintos |
|---:|---:|---:|
| 10.501 | 225–3.120 | 194 |
| 10.251 | 225–3.120 | 194 |
| 5.001 | 225–3.120 | 194 |
| 810 | 210–3.105 | 194 |
| 405 | 210–645 | 30 |

A ajuda de `gpu_control` anunciou os mesmos extremos. A tabela completa contém pontos discretos. No passo `841694.7`, o par `10501 2400`, presente na consulta da GPU, retornou código 2 e a mensagem `mem_clock fora do sanity range 100..4000 MHz`. A divergência ocorre na interface executável do wrapper. Uma segunda validação interna ou uma diferença de versão instalada explicaria o sintoma. A causa administrativa segue pendente. O teste não alterou a configuração. Um par válido é pré-condição e a verificação sob carga determina se a trava se mantém. [Pares do PCAD](https://gppd-hpc.inf.ufrgs.br/#orgb21dab3) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

O passo `841694.16` solicitou 2.400 MHz gráficos. A leitura NVML registrou 46 e 109 amostras com utilização ≥80% nas cargas térmicas residentes e de streaming, respectivamente. Todas observaram 2.400 MHz de SM, 10.251 MHz de memória e máscara de eventos zero. A primeira carga atingiu 3,42 s de janela efetiva de kernel antes do teto de repetições. A segunda chegou a 8,01 s. O diagnóstico comparou duas cargas escalares. O `auto` foi reconhecido para os dois resets e a leitura imediata posterior mostrou 2.805 MHz gráficos e memória em 10.501 MHz, com o dispositivo ainda em P0. No passo 7, após repouso, a leitura voltou ao estado inicial de 210/405 MHz. Persistence estava habilitado antes e depois do passo 16. Uma configuração inicial numérica implica reaplicar seu par e a leitura instantânea descreve o estado observado naquele momento. [Controle e epilog do PCAD](https://gppd-hpc.inf.ufrgs.br/#orgdadcfda)

Na calibração do passo `841694.17`, as nove cargas de Fletcher e HotSpot3D
cobriram FP32, FP64, BF16, FP16 e armazenamento E4M3. A leitura nas 18 regiões
de scout e verificação ficou em 10.251 MHz de memória em todas as 10.928 amostras,
inclusive nas 10.388 com utilização ≥80%. A verificação cobriu 142,67 s com
2.490 MHz de SM e zero eventos nas leituras sob carga. O scout teve 1.121 amostras
sob carga com eventos de limitação. As regiões são sondas da mesma alocação.
A série completa fica em `.reprohpc/validations/paper1-tupi2-841694/analysis-native-probe-clocks/`
com SHA-256 da tabela `9e4e928559295849087bb0bb122e69960d5407ef3bff09e0c105ce50e6bb3e3b`.
Essa evidência delimita a frequência observada por política e carga. Uma comparação
entre estados de memória requer observar transições ou comparar estados em condições
controladas e verificadas. [Recibo e origem](06-decisoes-e-pendencias.md)

O ReproHPC guarda a tabela consultada, a fase da falha, as configurações solicitadas e as verificações da carga. A opção `calibration_require_memory` impede o R5 de registrar uma trava somente gráfica. A etapa de fechamento executa o reset também em sessões interativas, registrando o reconhecimento do comando quando um intervalo de clocks fica sem leitura. Em batch, o registro mantém o epilog pendente até o fim do job. A recuperação por diário exige nova alocação exclusiva e o estado inicial declarado. [Contrato do framework](../reprohpc/docs/contract.md) · [R5](../lab-notebook/precision-replication-pilot/preregistration.qmd)

O driver 590.44.01 devolveu `[Requested functionality has been deprecated]` nos quatro
campos de application clocks. O recibo continua preservando o texto. A auditoria
passou a exigir leituras numéricas positivas para verificar coincidência com os
valores padrão. O campo `locked_range` registra separadamente a ausência de leitura.

As sondas de calibração executam a carga durante o soak e a janela de verificação.
O adaptador deixa de escrever o campo final da sonda, que é produzido depois da
janela medida. O JSON da aplicação, o checksum do estado, o NVML e o recibo dos
controles documentam a carga executada. Os ensaios de adequação usam seus próprios
campos, descritores e hashes. [Implementação da sonda](../applications/integration/probe_load.py)

## Verificar e analisar

```bash
reprohpc experiment fetch "$EXPERIMENT" --target "$TARGET" --execution "$EXECUTION_ID" --deployment "$PROFILE" --from "$SSH_ALIAS"
reprohpc results "$RUN" --inventory
reprohpc experiment analyze "$EXPERIMENT" --run "$RUN" --analysis diagnostics
python3 analysis/finalize.py "$EXPERIMENT" --run "$RUN"
```

O ReproHPC confere os recibos e o extrator congelado. A análise `diagnostics` produz observações, tentativas, sessões e reconciliação por ensaio. O exportador `factorial-input` mantém as tentativas nativas e cada linha prevista. O fechamento do diário usa uma ou mais execuções específicas e produz uma síntese em `experiments-results/<experimento>/analyses/`. [Diário](../lab-notebook/README.md) · [Plano estatístico](09-plano-de-analise.md)
