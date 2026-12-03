# Smoke sob orçamento de potência

Validação técnica do regime `power_budget` da calibração do ReproHPC, proposto na DEC-081. O [manifesto](experiment.json) repete o bloco atômico de 18 linhas do [smoke nativo](../native-stencil-smoke/experiment.json), com os mesmos níveis, semente e desenho. Só a calibração muda: memória travada, trava gráfica como teto e limite de potência padrão da placa, no grupo `power-budget`. Como no R5, o workload confere as duas travas (`--require-memory-clock`), o que aplica também a regra de validade das linhas do estudo.

O teto vem das cargas âncora que o limite de potência por software não limitou sem trava. Cada linha deve ficar no teto ou abaixo dele com esse evento NVML, sem evento térmico, de desaceleração por hardware ou de freio de potência, e no limite de potência calibrado. No `grace2` (L40S, 350 W), a varredura `841760` e o smoke `841761` dão a comparação sob a trava fixa de 900/9.001 MHz. As medições servem só à validação da automação e não confirmam hipóteses.

**Critérios de aceite, fixados em 03/12/2026 antes da coleta.** Em cada nó (`grace2` e `tupi2`), o smoke passa se:

1. a calibração registra o regime `power_budget`, o limite de potência aplicado igual ao padrão da placa (350 W no L40S, 450 W na RTX 4090) e uma trava verificada nas nove linhas âncora, com a memória travada em todas;
2. o teto vem das linhas que o limite de potência por software não limitou na sonda sem trava;
3. as 18 linhas terminam `ok` e válidas pela regra do estudo, sem violação de controle no ReproHPC;
4. nenhuma linha registra evento térmico, de desaceleração por hardware ou de freio de potência; um clock abaixo do teto só aparece com o limite de potência por software;
5. os recibos ficam idênticos nas cópias local e do PCAD.

**Emenda em 03/12/2026, depois da primeira execução no `tupi2` (Slurm `842898`).** A calibração travou
2.775/10.251 MHz a 450 W, e nove linhas passaram. No Fletcher FP32 em 376³, uma de 95 amostras ficou em 2.670 MHz,
abaixo do teto, sem evento registrado e com 449,5 de 450 W. O registro de eventos e o clock são lidos em instantes
diferentes, e a queda pode durar mais que a marca do limite. O ReproHPC já chama de limitada por potência a amostra
com o evento de software ou com consumo de pelo menos 98% do limite aplicado. O critério 4 passa a usar essa
definição: um clock abaixo do teto só aparece com potência limitada. As demais condições continuam iguais. A
primeira execução fica registrada como falha do critério 3 sob a regra original, e as novas execuções usam o
ReproHPC `3362fd7`.

A comparação com a trava fixa (`power-budget-compare.py`) é descritiva e não entra no aceite. Se algum critério falhar, a DEC-081 não entra em vigor e a falha é registrada com diagnóstico. [DEC-081](../../docs/06-decisoes-e-pendencias.md) · [Contrato da calibração](../../reprohpc/docs/contract.md#workload-driven-pcad-clock-calibration)
