# Validação consolidada do ReproHPC até P3

**[PENDENTE]** A verificação local da revisão consolidada terminou em 24/11/2026. Os dois jobs de validação operacional no PCAD seguem a DEC-070 e serão registrados aqui na submissão. [Decisão da validação](../../docs/06-decisoes-e-pendencias.md#dec-070--validação-consolidada-no-pcad-após-p2-e-p3) · [Implementação](../../docs/06-decisoes-e-pendencias.md#dec-071--implementação-consolidada-de-p12-a-p3-no-reprohpc)

## Objetivo e método

A validação verifica se a revisão que conclui P1.2 a P3 mantém o fluxo do estudo e se os novos mecanismos funcionam onde há recurso para exercitá-los. Ela produz evidência operacional, sem uso científico das medições. A verificação local cobre as suítes, a equivalência dos alvos compilados, a instalação limpa e o provedor AMD em hardware real. No PCAD, um job na Tupi e um na Grace executam o `publication-smoke` com a mesma revisão. Cada job vai para o nó elegível com a liberação prevista mais próxima.

## Identidades

| Item | Valor |
|---|---|
| Revisão do ReproHPC | `8a35de00126392258c76f9017305bb87cbd09db0` |
| Revisão de comparação | `00a69e7`, o `main` anterior |
| Controller | Wheel construído do commit limpo e instalado em ambiente novo com Python 3.12.3. A estação não tem Nix |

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

## Critério de aceite

Cada job deve terminar com `COMPLETED 0:0`, quatro linhas aceitas no plano congelado e recibos verificados na cópia da estação. Também devem ficar registrados o nó, os controles efetivos, a auditoria de baseline, as amostras NVML com energia por ensaio, a evidência RAPL e a liberação do scratch. Falhas e tentativas devem ser preservadas no inventário.
