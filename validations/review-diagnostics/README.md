# V23. Diagnósticos das revisões independentes

**[PROTOCOLO REGISTRADO em 07/12/2026, antes da coleta · CONCLUÍDO em 07/12/2026]** [Protocolo](protocolo.md).

Os três diagnósticos foram aprovados pelo responsável depois das [revisões independentes](../../docs/revisoes-independentes/README.md) do X6 e do X1:
- **(a)** sobrecarga de lançamento e sensibilidade à CPU no HotSpot3D 512²;
- **(b)** troca de kernel `opt1` × misto;
- **(c)** dependência do horizonte das transições do X1.

Todos rodam num único passo da alocação interativa `843694` no `tupi1`, com o menor conjunto de dados que responde às perguntas. A classe é de diagnóstico de desenvolvimento: não confirma hipóteses nem altera pré-registros ou protocolos registrados.

## Execução

- **Passo:** [`_tools/review-diagnostics.sh`](../_tools/review-diagnostics.sh), disparado pela fila do ReproHPC no nó alocado (`reprohpc queue`), sem processo persistente no nó de acesso. Ele:
  - aplica a CPU e a trava de GPU do protocolo com os utilitários do PCAD;
  - restaura o estado inicial na saída;
  - fecha a evidência com `MANIFEST.sha256`.
- **Driver:** [`_tools/review_diagnostics_driver.py`](../_tools/review_diagnostics_driver.py), executado dentro da imagem fixada. Antes da coleta, foi testado localmente com binários falsos.
- **Brutos:** em `raw-output/review-diagnostics/tupi1/`, fora do Git, com cópia no PCAD conferida pelo manifesto.
- **Tabelas derivadas:** em `results/review-diagnostics/`.

## Tentativas

- **`v23-843694-2`** (07/12, 17h45 UTC, revisão `1e06141`): parou no início do build, antes de qualquer medição. O `podman` sem root dos nós PCAD não tem o controlador `cpuset` (`crun: the requested cgroup controller cpuset is not available`). A restauração conferiu a CPU e o boost iguais aos iniciais. A evidência fica no estágio do PCAD. O script passou a fixar a afinidade com `taskset` em volta do `podman run`, como o ReproHPC faz nos ensaios do X6. O driver passou a registrar a afinidade vista dentro do contêiner em cada bloco. O protocolo não mudou.

- **`v23-843694-3`** (07/12, de 17h46 a 18h47 UTC, revisão `b872d09`): completa, com status 0 e sem falhas registradas. A evidência tem 8,9 MB, e o manifesto confere nas duas cópias (local e PCAD, `b41f7c31…`). O CTest passou. A checagem do CUDA Graph deu estados finais iguais com e sem grafo nas 6 combinações.

## Resultados

Tabelas geradas por [`_tools/review-diagnostics-analyze.py`](../_tools/review-diagnostics-analyze.py) em [`results/review-diagnostics/`](../results/review-diagnostics/summary.md). Leitura pelos limiares do protocolo: desprezível abaixo de 1%, pequeno de 1% a 5%, relevante a partir de 5%.

**Desvios em relação ao protocolo.**
1. **Trava gráfica.** O `gpu_control` aceitou o par de 10.251/2.790 MHz, e a memória ficou travada em 10.251 MHz. Mas o clock SM não passou de 2.535 MHz, sem razão de limitação registrada, embora o NVML anuncie máximo de 3.120 MHz, como no `tupi2`. A GPU já mostrava 2.535 MHz em repouso antes do passo.
   - Nas 12 execuções BF16 1024², houve limite de potência, com o clock entre 2.370 e 2.535 MHz e até 439 W.
   - A causa não foi identificada: configuração residual ou diferença da placa.
   - O critério de clock a 1% da trava marcou os 72 ensaios. Pelo protocolo, eles ficam na análise principal, e a sensibilidade "só válidos" fica vazia.
   - As condições são as mesmas para os dois braços de cada contraste, exceto o limite de potência das execuções BF16 1024².
   - O script de diagnóstico conferiu só o código de saída do `gpu_control`, não o clock alcançado sob carga, como o ReproHPC faz.
2. **Frequência da CPU.** O controle foi conferido no sysfs em cada bloco: governor `performance`, mínimo igual ao máximo no alvo, boost desligado. O critério por ensaio, de frequência atual das CPUs 12–15 a até 3% do alvo, marcou 18 ensaios. A marca vem de núcleos ociosos do conjunto, que informam frequência efetiva menor, e não de falha do controle.

**(a) Host e lançamento.**
- **CPU:** baixar a CPU de 2,1 para 1,2 GHz não muda o tempo de kernel em nenhuma célula. As razões vão de 0,999 a 1,005, todas desprezíveis. Neste nó, a frequência do host não limita o HotSpot3D na 512² nem na 1024², e uma CPU mais rápida, como a do Grace, também não deve limitar.
- **CUDA Graph:** ligar o grafo reduz o tempo na 512² em 7% a 9%, com razões de 0,905 a 0,933, relevantes. Na 1024², reduz em 1% a 2%, pequeno.
- **Leitura:** existe um custo fixo por lançamento do lado da GPU, de cerca de 0,6 µs por passo. Ele não depende da CPU e pesa nos passos curtos da 512².
- **Efeito no X6:** a razão BF16/FP32 na 512² é 0,843 sem grafo e 0,834 com grafo. O custo fixo aproxima as razões de 1 em cerca de 1 ponto percentual.

**(b) Troca de kernel.**
- `fp32mixed`/`fp32` dá de 1,007 a 1,008 na 1024² (desprezível) e de 1,008 a 1,029 na 512² (pequeno).
- A troca do kernel `opt1` pelo misto explica no máximo cerca de 3% do tempo.
- As razões com o mesmo kernel ficam perto das do X6:
  - BF16/`fp32mixed` de 0,214 a 0,216 na 1024² e de 0,81 a 0,83 na 512²;
  - BF16/`fp32` de 0,216 a 0,218 e de 0,83 a 0,84.

**(c) Horizonte das transições do X1.**
- **Critério de aceitação:** atendido. As 46 execuções com ponto correspondente reproduzem o erro do X1 em 5.000 passos, com diferença relativa máxima de 3,4 × 10⁻¹⁴, mesmo noutro nó e noutra revisão do binário.
- **Menor M que atende a 0,001 K** em todas as sementes ("alguma semente" entre parênteses, quando difere):

  | Série | Malha | 2.500 | 5.000 | 7.500 | 10.000 |
  |---|---|---|---|---|---|
  | Incremento, SR | 1024² | > 8 | 8 (7) | 6 (5) | 3 |
  | Incremento, SR | 512² | 6 | 4 | 3 | 3 |
  | Incremento, RN | 1024² | > 10 | 9 | 9 | 8 |
  | Incremento, RN | 512² | 9 | 9 | 8 | 8 |

- **O erro cai ao longo da simulação.** A difusão amortece o erro do transitório. Os "3 bits a mais" da 1024² em 5.000 passos desaparecem em 10.000, onde as duas malhas pedem M = 3 no incremento com SR.
- **No incremento com RN**, o M = 10 erra mais que o M = 9 em todos os horizontes da 1024².
- **O estado com SR nunca atinge 0,001 K.** O erro em t = 0 é a quantização das entradas: de 16 K (E5M6) a 1 K (E5M10) na 1024², e de 1 K a 0,06 K na 512². Ele decai com o tempo, até 0,08 K e 0,04 K em E5M10 em 10.000 passos. Isso apoia o achado I2 da revisão do X1: a série de estado mede sobretudo o efeito da quantização das entradas.

**Limitações.**
- Nó diferente dos experimentos, com o clock gráfico em 2.535 MHz.
- Uma alocação só e três réplicas por braço.
- Regiões de 10 s.
- Duas sementes no item (c).
- Classe de desenvolvimento: diagnóstico, sem valor confirmatório.
