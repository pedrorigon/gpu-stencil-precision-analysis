# Scripts de operação usados no nó do PCAD (Etapa 2)

Ficam como registro de como as campanhas de 08/11 foram conduzidas. Para rodar experimentos, use
`experiments/runner/slurm/factorial.sbatch` (DEC-031), que substitui esta fila; nada nele depende destes scripts.

Versões parametrizadas dos scripts que coordenaram a execução dos experimentos no nó alocado, dentro do job Slurm do autor.
Usuário, diretórios, nó e job vêm do ambiente (`PCAD_USER`, `PCAD_SCRATCH`, `PCAD_BACKUP`, `PCAD_NODE`, `SLURM_JOB_ID`;
`PCAD_LOW_PRIORITY` define o prefixo de baixa prioridade das cópias; `PCAD_STOP_AT`, a hora em que `guard2.sh` para a fila). Os valores efetivamente usados estão registrados nos
metadados de cada campanha (`campaign.json`) e no registro de pausas do operador (`data/raw/continuation/operator_pauses.log`).

- `chain3.sh`: fila de campanhas do experimento de escalabilidade e de repetibilidade, uma após a outra, com `run_campaign.py`
  na imagem do contêiner.
- `guard2.sh`: cópia periódica dos dados em texto para a área do usuário e parada da fila numa fronteira de linha antes do fim
  do job.
- `pause_lib.sh`: pausas registradas da fila, para medições auxiliares sem disputar a GPU.
- `apply_b.sh`: aplicação da decisão de restringir o experimento de escalabilidade às malhas em que todas as estratégias cabem
  (gera os desenhos de continuação com `experiments/design/continue_campaign.py` e reaproveita as referências FP64).
- `evolution.sh`: medição da evolução temporal do erro do HotSpot3D (`experiments/runner/accuracy_evolution.py`).
