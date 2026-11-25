# Validação consolidada do ReproHPC até P3

**[PENDENTE]** A verificação local da revisão consolidada terminou em 24/11/2026. Às 23h03 BRT, o Slurm aceitou o job `840484` na partição Tupi e o `840485` na Grace, com a mesma revisão. **[VALIDADO] Cancelamento.** A pedido do usuário, os dois jobs foram cancelados às 23h26 BRT, ainda pendentes. A implementação da proposta não estava completa, e a validação de campo deve usar a revisão final. O `sacct` registrou `CANCELLED` e `None assigned` para ambos. A validação será submetida de novo, com um job por família, quando a implementação terminar. [Decisão da validação](../../docs/06-decisoes-e-pendencias.md#dec-070--validação-consolidada-no-pcad-após-p2-e-p3) · [Implementação](../../docs/06-decisoes-e-pendencias.md#dec-071--implementação-consolidada-de-p12-a-p3-no-reprohpc)

## Objetivo e método

A validação verifica se a revisão que conclui P1.2 a P3 mantém o fluxo do estudo e se os novos mecanismos funcionam onde há recurso para exercitá-los. Ela produz evidência operacional, sem uso científico das medições. A verificação local cobre as suítes, a equivalência dos alvos compilados, a instalação limpa e o provedor AMD em hardware real. No PCAD, um job na Tupi e um na Grace executam o `publication-smoke` com a mesma revisão. Cada job vai para o nó elegível com a liberação prevista mais próxima.

## Identidades

| Item | Valor |
|---|---|
| Revisão do ReproHPC | `8a35de00126392258c76f9017305bb87cbd09db0` |
| Revisão de comparação | `00a69e7`, o `main` anterior |
| Controller | Wheel construído do commit limpo e instalado em ambiente novo com Python 3.12.3. A estação não tem Nix |
| Revisão do estudo | `47fd981af011bbf10f43299cc61a9b10425b0428` |
| SHA-256 do worker embutido | `fe7d57ad11bd360e81a102a5e7f246edbbfcf4fcc72e8d1f4ec2a76e9afec486` |
| SHA-256 do bundle de `d285fc3` a `47fd981` | `0f1efd002d15b8dc301fad9067ca0bcfcdbd7a4645c1871af90352fe6d07502d`, 967.465 bytes |
| SHA-256 do plano CSV | `64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285` nos dois alvos |

## Verificação local

| Verificação | Resultado |
|---|---|
| Suíte do ReproHPC | 399 testes passaram e 3 foram ignorados em Python 3.12.3 e 3.10.21 |
| `tests/runner` do estudo | 154 testes passaram e 1 foi ignorado |
| `tests/analysis` do estudo | 47 testes passaram e 8 foram ignorados por falta do R. Dois módulos que exigem numpy não foram coletados |
| Nove alvos dos quatro experimentos | Compilação e planos iguais aos de `00a69e7`. Diferem só os metadados do inventário PCAD datado nos oito alvos PCAD |
| Wheel | Inclui perfis, esquemas, backends e o script de diagnóstico. Reporta `8a35de0` em ambiente limpo, sem variáveis de ambiente |

## Provedor AMD na estação

A estação local tem um Intel Core i9-10850K e duas Radeon RX 6700 XT (`gfx1031`) com ROCm 7.2.4, amd-smi 26.2.2 e kernel 7.0.0-42. O `amd-smi list` reportou o mesmo UUID, `00ff73df-0000-1000-8000-000000000000`, para as duas placas. O provedor passou a nomeá-las pelo endereço PCI (`PCI-0000:03:00.0` e `PCI-0000:06:00.0`) e guarda o UUID reportado. Cada consulta de métricas levou cerca de 0,15 s.

Uma sessão nativa com `ROCR_VISIBLE_DEVICES=1`, amostragem de 0,5 s e limite observacional de 95 °C executou duas réplicas de `sleep 3`. Os dois ensaios foram aceitos com 6 amostras cada, todas `UNTHROTTLED`. O recibo da publicação foi verificado. A primeira amostra registrou 500 MHz de GFX, 96 MHz de memória, 11 W e 32 °C na borda da GPU 1. Na mesma sessão, a descoberta registrou RAPL indisponível porque `energy_uj` só é legível pelo root, e `perf` indisponível com `perf_event_paranoid` igual a 4. Nenhum dos dois alterou a aceitação.

## Inventário do PCAD

A consulta de 25/11/2026 às 01h51 UTC no frontend usou só `sinfo -N` e `scontrol show partition`. Ela confirmou `tupi[1-6]` com RTX 4090, `grace[1-2]` com L40S e `poti[1-5]` com RTX 4070, em partições exclusivas com limite de 24 h. Todos os nós dessas três famílias estavam alocados. A lista empacotada da Poti foi corrigida, e o inventário passou a registrar fonte e horário. O nó `sirius` tem uma AMD RX 7900 XT e estava ocioso. Ele não entra nesta validação.

## Configuração dos jobs

Os alvos `tupi` e `grace` do `publication-smoke` usam o provedor `nvidia-nvml` e registram RAPL como evidência observacional. O plano tem as mesmas quatro linhas de Fletcher e HotSpot3D em FP32 e FP64, com semente e ordem do CSV `64e56289`. Os controles da política `pcad`, a calibração de clock e a publicação seguem a configuração já validada.

## Submissão

A consulta das 02h03m00s UTC, imediatamente anterior à submissão, encontrou as seis Tupi e as duas Grace alocadas. Na Tupi, os términos previstos mais próximos eram os da `tupi3`, `tupi4` e `tupi5`, entre 08h30 e 08h32 BRT de 25/11. Três jobs pendentes de prioridade 33074 pediam esses três nós nominalmente, e outros três dependiam de jobs anteriores nos mesmos nós. As duas Grace tinham término previsto às 10h58 BRT.

Fixar o nó de menor término colocaria o job atrás dos pedidos nominais. Por isso, cada job foi submetido à partição da família. O Slurm o inicia no primeiro nó elegível que liberar, e a fixação do ReproHPC mantém a execução nesse nó. A requisição pediu um nó exclusivo, uma GPU, quatro CPUs e o QoS `short`, com quatro horas em `--time` e `--time-min` e aviso 300 segundos antes do fim. A cota tinha zero jobs em execução e zero submetidos.

| Alvo | Job | Run ID | ID de execução | SHA-256 da configuração congelada |
|---|---|---|---|---|
| Tupi | `840484` | `b28e17b8ec624a609e6ddcd9c4e1108b` | `20261125T020324Z_8a35de001263_47fd981af011_b28e17b8ec624a609e6ddcd9c4e1108b` | `eb2e21b9e8b14947e22f54421947f1e4ede1e20135fdc4e0f1ce979efeba2abe` |
| Grace | `840485` | `e7af24f09b3f4462a00958e253ece9e3` | `20261125T020330Z_8a35de001263_47fd981af011_e7af24f09b3f4462a00958e253ece9e3` | `c9201371e40e13842a7c30512d999828ce76b1d9647475d6fc0c14d7a3c4395d` |

A prévia, o plano, as consultas à fila e as respostas das submissões estão em `results/tmp/consolidated-validation-20261124/`. O estado congelado de cada alvo fica no subdiretório com o nome do alvo. O destino remoto é `~/gpu-stencil-precision-analysis/experiments-raw-output/publication-smoke/<nó>/<id-de-execução>/`.

## Critério de aceite

Cada job deve terminar com `COMPLETED 0:0`, quatro linhas aceitas no plano congelado e recibos verificados na cópia da estação. Também devem ficar registrados o nó, os controles efetivos, a auditoria de baseline, as amostras NVML com energia por ensaio, a evidência RAPL e a liberação do scratch. Falhas e tentativas devem ser preservadas no inventário.
