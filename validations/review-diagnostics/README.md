# V23. Diagnósticos das revisões independentes

**[PROTOCOLO REGISTRADO em 07/12/2026, antes da coleta]** [Protocolo](protocolo.md).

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

## Resultados

**[PENDENTE]** Coleta em andamento.
