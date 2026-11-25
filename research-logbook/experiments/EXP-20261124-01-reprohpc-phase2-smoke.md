# Smoke da fase 2 do ReproHPC no PCAD

Em 24/11/2026, o Slurm aceitou o job `840398` na Grace às 15h23 BRT e o job `840399` na `tupi3` às 15h30 BRT. Na consulta após a segunda submissão, ambas as execuções aguardavam alocação com previsão de início `N/A`.

**[VALIDADO] Cancelamento.** A pedido do usuário, ambos os jobs foram cancelados em 24/11/2026 enquanto estavam pendentes. O `sacct` registrou `CANCELLED` e `None assigned` para os dois. **[PENDENTE]** A validação operacional da revisão atual segue a DEC-070. [Decisão e critérios](../../docs/06-decisoes-e-pendencias.md#dec-070--validação-consolidada-no-pcad-após-p2-e-p3)

## Objetivo e método

A validação verifica se a política de admissão do PCAD e o adaptador Slurm da fase 2 sustentam o fluxo já aceito no Tupi. O `publication-smoke` fixa quatro tratamentos de Fletcher e HotSpot3D em FP32 e FP64 e conserva a ordem do piloto da fase 0. A execução é evidência operacional. [Protocolo](../../experiments/publication-smoke/experiment.json) · [Aceite da fase 0](EXP-20261118-04-reprohpc-phase0-acceptance.md)

O alias `gppd` autenticou pelo agente SSH da sessão gráfica. Os nós Tupi e Grace estavam ocupados. A escolha do alvo `grace` usou a primeira liberação prevista entre as alocações ativas e a confirmação de que o job histórico `838596` terminou cancelado antes de obter um nó. O checkout remoto continha o commit base `d285fc3`, e o arquivo aarch64 da imagem CUDA estava legível.

A requisição pediu um nó exclusivo da Grace, uma GPU, quatro CPUs e o QoS `short`. O inventário da Grace registra GPUs L40S. A prévia e a admissão consultaram o `MaxWall` de quatro horas e a cota de 10 jobs em execução e 25 submetidos por usuário. A cota tinha zero jobs em ambas as contagens. O Slurm recebeu quatro horas em `--time` e `--time-min`, com aviso 300 segundos antes do fim. O smoke publica checkpoints em intervalos de cinco segundos entre ensaios.

## Identidades e registros da Grace

| Item | Valor |
|---|---|
| Revisão do estudo | `7a92d60803a12f05d5c800783edb2ac345c3cd0d` |
| Revisão do ReproHPC | `471093ef8461e6035b5440e442b7a83d3e1febca` |
| SHA-256 do worker | `1275b14ed6973da47d9355d2792578d847cf0abc6cd83359c69cbdf3bd029c97` |
| SHA-256 do bundle | `3cc23ce65940cb9e1b78b29fadc138205c78f8f29e9b17663246bc49afa814d1` |
| SHA-256 do plano CSV | `64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285` |
| Run ID | `6b706f54e85340b09731605bbe47259f` |
| ID de execução | `20261124T182322Z_471093ef8461_7a92d60803a1_6b706f54e85340b09731605bbe47259f` |

A prévia, o plano, a submissão e a primeira consulta da fila estão em `results/tmp/reprohpc-phase2-20261124/`. O estado congelado está no subdiretório `grace/`. O destino remoto declarado é `~/gpu-stencil-precision-analysis/experiments-raw-output/publication-smoke/<nó>/<id-de-execução>/`.

## Execução adicional na Tupi

A consulta de 24/11 às 15h29m51s BRT registrou as seis Tupi alocadas. A alocação em curso na `tupi3` tinha o menor horário de término, 25/11 às 08h30m47s BRT. A configuração compilada do alvo `tupi` recebeu `--node tupi3`. O Slurm registrou `ReqNodeList=tupi3` e `PENDING (ReqNodeNotAvail, UnavailableNodes:tupi3)`.

O plano CSV, o worker, a revisão do estudo e a revisão do framework coincidem com os da Grace. Os dois bundles passaram em `git bundle verify` e anunciam a mesma revisão do estudo. O arquivo x86_64 da imagem CUDA estava legível no PCAD. A prévia e a admissão registraram uma submissão existente na cota `short`, a da Grace.

| Item | Valor |
|---|---|
| Run ID | `888984635765423c812dee3bb0214388` |
| ID de execução | `20261124T182956Z_471093ef8461_7a92d60803a1_888984635765423c812dee3bb0214388` |
| SHA-256 da configuração congelada | `c87650646796a752e81e074e4f78b49fdd8a4363524fd629961aab4f970d2383` |
| SHA-256 do bundle | `7a198ba4576e4d40deffea40d58af6e058a0b4940d30d6484b4d55cae17e75a3` |

A consulta que determinou o nó, a prévia, o plano e a submissão ficam em `results/tmp/reprohpc-phase2-20261124/`. O estado congelado está no subdiretório `tupi3/`.

## Ensaio de verificação e análise na estação de trabalho

Em 24/11, a cópia do smoke histórico `838717` da `tupi4` preservou os hardlinks com `rsync -aH`. O ReproHPC `471093e` verificou os três checkpoints e o recibo final, que abrange 300 arquivos e as quatro linhas aceitas. O marcador confirmou publicação e liberação do scratch.

As análises declaradas `diagnostics-v1` e `factorial-input` rodaram no controller Nix a partir do checkout isolado `7a92d60`. O sufixo local `-rehearsal` distinguiu os novos arquivos dos resultados históricos versionados. A ingestão gerou 24 observações e 12 PDFs. Duas observações continuaram marcadas como ausentes para a métrica por plano interior de Fletcher nas linhas de HotSpot3D. As tabelas `observations.csv`, `attempts.csv`, `runs_all.csv` e `design.csv` foram reproduzidas byte a byte. A evidência do ensaio está em `results/tmp/reprohpc-phase2-20261124/rehearsal/`.

## Critério de aceite

O aceite de cada execução exige `COMPLETED 0:0`, quatro linhas elegíveis no plano congelado, identificação do nó e dos controles efetivos, recibos verificados na cópia da estação de trabalho e confirmação da liberação do scratch. A ingestão e a consolidação devem preservar os artefatos, as falhas e as métricas de todas as linhas. [Fluxo de integração](../../docs/reprohpc-integration.md#verify-and-analyze)
