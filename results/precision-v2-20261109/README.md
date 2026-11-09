# Resultados da implementação de precisão

O [relatório completo](relatorio-implementacao.md) reúne diagnóstico, validação numérica, comparações animadas e
medições. Os [contratos por estratégia](strategy_contracts.csv) distinguem armazenamento, operandos, produtos,
acumulação e backend. Os [testes](tests/summary.json) e as [comparações entre campanhas](cross-campaign-evidence.json)
preservam as evidências que sustentam as conclusões.

Esta publicação contém tabelas, métricas por execução, GIFs, figuras, logs, fontes da análise e arquivos de proveniência.
`PUBLISHED.sha256` verifica os arquivos versionados, com caminhos relativos a este diretório:

```sh
sha256sum -c PUBLISHED.sha256
```

Os estados completos `.bin`, os executáveis congelados e os diretórios brutos `data/raw/precision-v2-*` ficam
preservados no ambiente de coleta e não integram o Git. Os manifestos completos `MANIFEST.sha256` desse ambiente
também não são o manifesto desta publicação: incluem estados binários e outros arquivos locais. Seus hashes e os
hashes dos estados permanecem nos metadados publicados. Recalcular as métricas a partir dos estados requer os dados
brutos preservados ou uma nova coleta; tabelas publicadas não substituem esses dados.

Os comandos de compilação, coleta e análise estão na [documentação](../../docs/08-implementacao-precisao-v2.md).
Os resultados locais são de uma RTX 3070 SM86. FP8 MMA foi apenas compilado e inspecionado para SM89; não foi
executado nesta GPU. Emulação INT8 de alta precisão mantém reconstrução e epílogo FP64 nativos declarados.
