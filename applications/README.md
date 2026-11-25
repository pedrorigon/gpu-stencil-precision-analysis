# Aplicações

| Caminho | Responsabilidade |
|---|---|
| `fletcher/` e `hotspot3d/` | Solvers, manifestos `application.json` e cargas por aplicação |
| `common/` | Formatos numéricos, instrumentação nativa de GPU, metadados CUDA e comparador de estados |
| `build.sh` e `cmake/` | Receita de build, metadados da revisão e configuração CUDA |
| `third_party/` | Origens, licenças, manifesto de hashes e código original para regressão |
| `integration/` | Tradução do plano ReproHPC, catálogo de estratégias, medição e diagnóstico por ensaio, adaptação das métricas |

Cada manifesto declara as cargas e estratégias aceitas. O ReproHPC grava os hashes dos catálogos consultados. `integration/dispatch.py` prepara os binários com CUDA 12.9, valida a preparação e despacha a linha do plano verificado. `measurement.py` registra cada tentativa com tempos e evidência numérica. `probes.py` coleta evidência de campos, refinamento FP64 ou perfis Nsight em linhas próprias. A validade, a aceitação de p e q e os desfechos tipados seguem o plano de análise.

O parâmetro do desenho `strategy_id` seleciona a identidade científica. O catálogo resolve essa identidade para `implementation_id`, que também é o argumento `precision` dos binários. Cada linha registra a versão do kernel. [Catálogo](../docs/10-catalogo-de-estrategias.md) · [Artefatos](../docs/stencil-artifact-schema.md) · [Build](../docs/cuda-build.md)
