# V23. Diagnósticos das revisões independentes (`tupi1`): protocolo

**Registrado em 07/12/2026, antes da coleta.** Pedido e aprovação do responsável em 07/12/2026 (itens a, b e c), depois das [revisões independentes](../../docs/revisoes-independentes/README.md) do X6 e do X1. Validação de diagnóstico (DEC-080): as medições podem motivar decisões, mas nunca confirmam hipóteses. Nada aqui altera pré-registros, análises registradas ou protocolos de experimentos. Este texto não muda depois da coleta; desvios e resultados vão no [README](README.md).

## Perguntas

| Item | Pergunta | Origem |
|---|---|---|
| (a) | No HotSpot3D 512², com passos de 6 a 8 µs, o tempo de kernel depende do host? Duas medidas: a sobrecarga de lançamento, por CUDA Graph ligado contra desligado, e a sensibilidade à frequência da CPU, base de 2,1 GHz contra 1,2 GHz | X6-M10 e C2(ii); resposta 2.3 ao responsável |
| (b) | Quanto do "efeito da precisão" do X6 no HotSpot3D vem da troca de kernel? O FP32 do X6 usa o kernel `opt1`; as reduzidas usam o kernel misto, com índices de 64 bits. O `fp32mixed` roda FP32 no kernel misto | X6-I4 |
| (c) | As transições de adequação do X1 no HotSpot3D dependem do horizonte? Medir em 2.500, 5.000, 7.500 e 10.000 passos | X1-I2, X1-C2 e pergunta 5 do revisor |

No item (c), a série de estado com SR não atinge 0,001 K até E5M10 no X1; as transições estão nas séries de incremento. Por isso o item cobre as três séries do HotSpot3D: estado com SR, incremento com SR e incremento com RN. O controle com potência e temperatura inicial em FP32 (X1-I2) exigiria mudar o código e fica fora, como combinado.

## Plataforma e preparo

- **Nó:** `tupi1` (RTX 4090), na alocação interativa `843694` aberta pelo responsável. Não é o nó do X6 (`tupi2`) nem do X1 (`tupi6`). Os itens (a) e (b) são contrastes dentro do `tupi1` e não se comparam com tempos absolutos de outros nós. O item (c) é numérico e determinístico: a reprodução do X1 em 5.000 passos é verificada.
- **Execução:** um único passo da alocação, disparado pela fila do ReproHPC no próprio nó. É classe de desenvolvimento (`automation_validation_only`), como as triagens técnicas da V11: roda os binários diretamente, fora da publicação do ReproHPC. Toda saída fica com manifesto SHA-256 e em duas cópias, no PCAD e local.
- **Código:** a revisão do commit que traz este protocolo, aplicada por bundle sobre o checkout do cluster, na imagem `sha256:f26c310d…`. Compilam-se só `hotspot3d`, `hotspot3d_nofma` e `stencil_compare`.
- **Correção antes de medir:**
  - o CTest `^(test_hotspot3d_(analytic|cpu_bitwise|modes)|test_stencil_compare)$` tem de passar;
  - para cada implementação e malha, o estado final de 200 passos em modo `validate` tem de ter o mesmo SHA-256 com e sem `--cuda-graph`.

## Controles

- **GPU:**
  - trava pareada de 10.251 MHz de memória e 2.790 MHz gráficos, o regime do X6 no `tupi2`, aplicada com `gpu_control`. Se o nó recusar esse par, usa-se o primeiro aceito da lista 2.775, 2.760, 2.745, 2.730, 2.715, 2.700, 2.520 e 2.490 MHz, e o valor usado fica registrado;
  - limite de potência padrão de 450 W, só lido.
- **CPU:**
  - governor `performance`, mínimo igual ao máximo no braço do ensaio e boost desligado;
  - braço **base** em 2.100.000 kHz, a condição do X6 no `tupi`; braço **baixo** em 1.200.000 kHz, o menor nível do nó;
  - contêiner nas CPUs 12–15, como no X6.
- **Estado do nó:** o estado inicial da CPU (governor, mínimo e máximo por CPU, e boost) e da GPU é lido antes. Na saída, mesmo com erro, ele é restaurado: CPU como estava e `gpu_control auto`.

## Desenho dos itens (a) e (b)

- **Fatores:** implementação (`fp32`, `fp32mixed`, `bf16`) × malha (512×512×8 e 1024×1024×8, 5.000 passos, entrada sintética com semente 1, bloco 64×4, como no X6) × CUDA Graph (desligado, ligado). São 12 células.
- **Blocos:** 6, alternando o braço de CPU (base, baixo, base, baixo, base, baixo). Em cada bloco, as 12 células rodam em ordem sorteada com a semente 20261207 mais o número do bloco. São 72 ensaios, com 3 réplicas por célula e por braço.
- **Ensaio:** a linha de comando do X6, com uma diferença: região medida de 10 s (`--min-region-s 10`) no lugar de 30 s, para reduzir a coleta. As demais opções são `--warmup-ms 500`, `--nvml-interval-ms 20`, `--host-memory pinned`, `--no-save-final` e modo `benchmark`.
- **Registro por ensaio:**
  - o `result.json`;
  - a frequência atual das CPUs 12–15, antes e depois;
  - os clocks e a potência da GPU, antes de cada bloco.
- **Desfechos:** `kernel_time_per_sim_s` (mediana das repetições, eventos na GPU) e `kernel_region_host_s` (relógio do host) como diagnóstico.
- **Estimandos, em razões de `kernel_time_per_sim_s`:**
  - **G** = grafo ligado / desligado, mesmo bloco;
  - **C** = braço baixo / braço base, pareando o bloco de CPU baixa com o bloco base anterior;
  - **K** = `fp32mixed` / `fp32`, mesmo bloco;
  - também `bf16`/`fp32` e `bf16`/`fp32mixed`.

  Resumo por célula: mediana das 3 réplicas e intervalo mínimo–máximo. Sem inferência confirmatória.
- **Validade do ensaio:**
  - saída 0;
  - clock SM médio a até 1% da trava;
  - frequência atual das CPUs 12–15 a até 3% do alvo do braço.

  Ensaios fora disso ficam marcados e entram numa sensibilidade, não são descartados.

## Desenho do item (c)

- **Séries:** formatos lógicos (`exmyd`), com as opções do X1:
  - estado com SR de E5M6 a E5M10;
  - incremento com SR de E5M3 a E5M8;
  - incremento com RN de E5M8 a E5M10.

  O incremento com SR estende a janela do X1 até M = 8, para delimitar a transição na 1024².
- **Sementes:** com SR, as duas primeiras do X1 (`10152557716779185918` e `2454401056476205176`); com RN, a primeira.
- **Malhas:** 512² e 1024² × 8.
- **Execuções:** 10.000 passos, com o campo completo gravado em 2.500, 5.000, 7.500 e 10.000 (`--state-every 2500 --state-stride 1`) e `--diagnostics`, em modo `validate`. Uma referência FP64 por malha, com as mesmas opções. São 52 execuções.
- **Métricas:** o erro de cada instante vem do `stencil_compare` sobre o volume completo da amostra contra a referência no mesmo instante: erro absoluto máximo (métrica da DEC-046), RMSE e erro médio assinado. Os campos são apagados depois da comparação; ficam as métricas e os SHA-256.
- **Critério de aceitação:** em 5.000 passos, o erro máximo de cada execução com as sementes do X1 tem de igualar o do X1 (diferença relativa ≤ 10⁻⁹), o que confere determinismo e método. Se não igualar, o item (c) fica indeterminado e a diferença é investigada.
- **Estimandos:**
  - erro por instante;
  - transição por instante, como o menor M que atende a 0,001 K em todas as sementes ("todas") e em alguma ("alguma");
  - inclinação local de log₂(erro) entre M consecutivos.

## Leitura fixada antes da coleta

Limiares diagnósticos para |razão − 1|: abaixo de 1% é desprezível; de 1% a 5% é pequeno; a partir de 5% é relevante (o SESOI do X6).

- **(a)**
  - Se C na 512² com grafo desligado ficar a até 1% de 1, a frequência do host não limita o HotSpot3D 512² neste nó, nem na base nem abaixo dela. Uma CPU mais rápida, como a do Grace, tende a pesar ainda menos.
  - Se C passar de 5%, o host limita na CPU baixa, e a base pode estar perto do limite.
  - Se G na 512² ficar em 0,95 ou menos, a sobrecarga de lançamento é de pelo menos 5% de um passo, e as razões do X6 na 512² carregam um custo fixo por passo que as aproxima de 1.
- **(b)** Se K sair de [0,95; 1,05], a troca de kernel pesa de forma relevante nas razões do X6 naquela malha. Nesse caso, `bf16`/`fp32mixed` mede o efeito da precisão com o mesmo kernel.
- **(c)** Se a transição em 10.000 ou 2.500 passos diferir da de 5.000, as transições do X1 dependem do horizonte, e o resultado vale só para 5.000 passos.

## Limitações declaradas

- Outro nó.
- Uma alocação só, sem variância entre alocações.
- Regiões de 10 s.
- Três réplicas por braço.
- Classe de desenvolvimento.
- No item (c), duas sementes e as cargas sintéticas do X1, cuja física muda entre 512² e 1024² (X1-C2).
