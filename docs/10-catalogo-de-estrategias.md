# Identidade das estratégias de precisão (DEC-049)

O catálogo é organizado por aplicação. A chave científica é `(application, strategy_id)`. O identificador
usa letras minúsculas, dígitos e hífens. Ele começa pelo formato ou pela precisão a que o mecanismo se
refere e descreve a característica distintiva. O rótulo é texto em português para figuras e tabelas.
Armazenamento, bits por valor, coeficientes, cálculo, acumulação, RN ou SR, formulação, escala, compensação
e emulação ficam em campos estruturados.

| Aplicação | Identificador | Rótulo | Implementações |
|---|---|---|---|
| Ambas | `fp16-state` | FP16 · estado | `fp16s`, com cálculo e acumulação FP32 |
| HotSpot3D | `fp16-increment-sr` | FP16 · incremento com SR | `fp16dsr` |
| Fletcher | `fp32-bf16-coefficients` | FP32 com coeficientes BF16 | `fp32mbf16` |
| Fletcher | `fp16-tensor` | FP16 nos Tensor Cores | `tc16` e `tc16v2` a `tc16v10` |
| Ambas | `fp64-int8-emulated` | FP64 por componentes INT8 | MMA, resíduos CRT ou DP4A, com reconstrução FP64 |

`implementation_id` seleciona o binário ou a opção de execução. `kernel_version` identifica a revisão
do kernel. A unidade, o algoritmo, a contração FMA, o nível mínimo de arquitetura e as precisões efetivas
de cálculo e acumulação ficam na implementação. No HotSpot3D, `steps_per_tile` registra o número de
passos das variantes de fusão temporal.

O [catálogo v2](../catalogs/strategy-catalog.json) mapeia os 129 identificadores históricos e as 13
versões da DEC-048. A tag `catalog-v1` contém a revisão de origem, com o SHA-256 verificado pelo runner.
Os identificadores antigos continuam selecionando suas implementações originais. Por exemplo:

```bash
python3 applications/shared/stencil/strategy_registry.py fletcher tc16v8
python3 applications/shared/stencil/strategy_registry.py fletcher fp16-tensor --implementation tc16v8
```

## Execuções novas e leitura histórica

The archived generator with `--catalog-v2` selected one implementation per strategy. The native adapter records
`strategy_id`, `implementation_id`, `kernel_version` e `strategy_label`. `precision` conserva o id usado
pelo executável, pelas referências FP64/FP32, pelos caminhos dos estados, pela consolidação e pelo cálculo
dos contrastes. O runner confere o SHA-256 e arquiva o catálogo em `inputs/strategy-catalog.json` junto
com o desenho. O mesmo mapeamento pode ser lido com `strategy_registry.py --catalog <snapshot>`.

Select an explicit implementation per case in a new ReproHPC plan.

```bash
reprohpc plan --template applications/shared/stencil/run.sh --stage applications/shared/stencil/dispatch.py \
  --case '{"application":"fletcher","workload_id":"fl-tti-unified-smoke","strategy_id":"fp16-tensor","implementation_id":"tc16v8"}' \
  --case '{"application":"fletcher","workload_id":"fl-tti-unified-smoke","strategy_id":"fp64-int8-emulated","implementation_id":"tci8fp64v5"}' \
  --plan-csv smoke_catalog_v2.csv
```

O runner aceita `--select strategy_id=fp16-tensor`. A análise registra a tabela de identidades quando os
campos estão presentes e usa o rótulo nas figuras de razões, distribuições e contrastes. Quando o mesmo
nome científico tem múltiplas implementações nos dados, a figura distingue a implementação. Os CSVs,
manifests, checkpoints e relatórios anteriores continuam ligados aos identificadores que gravaram.

## Consolidações e evidência

- As 13 versões da DEC-048 são implementações das duas políticas originais. O padrão continua na versão
  1. As escolhas de versão para novas medições ficam fixadas no desenho.
- Os checksums da validação `cc3ece1` coincidem nos dois nós e nas dez réplicas por nó para `bf16`
  e `bf16diff` no Fletcher, para os três caminhos INT8 em ambas as aplicações e para as variantes
  de fusão do incremento FP32 no HotSpot3D. As opções de implementação são mantidas para reprodução
  e ablação. As equivalências são as observadas nas cargas da validação.
- A fusão da forma absoluta `fp32t2` e `fp32t4` tem identidade própria. O FP32 absoluto de referência
  apresenta checksum diferente. A aritmética E5M2 em software e a estratégia E5M2 com Tensor Cores
  conservam identidades distintas porque exercitam mecanismos diferentes, apesar da coincidência
  de checksum observada no caso térmico.

**[PENDENTE]** A seleção científica de estratégias para a campanha do artigo depende da adequação
da DEC-050. A migração dá acesso aos negativos e aos controles da validação com os mesmos binários.
