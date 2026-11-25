# Fontes de terceiros

Cópias **intocadas** dos códigos originais, versionadas para proveniência, licença e testes de regressão
(DEC-001). O código adaptado e editável fica em [`../src/`](../src/); nada aqui deve ser alterado.

| Fonte | Origem | Commit | Licença | Uso no projeto |
|---|---|---|---|---|
| `rodinia_3.1/` (subconjunto HotSpot3D) | <https://github.com/HPC-FAIR/rodinia_3.1> | `366b283456506ef2fe2c2b7dc5e83e941ffc5524` | Rodinia/University of Virginia, estilo BSD ([`rodinia_3.1/LICENSE`](rodinia_3.1/LICENSE)) | baseline FP32 original (`cuda/hotspot3D/3D.cu`, `opt1.cu`), dados de entrada e harness de regressão |
| `fletcher-mixed-precision/fletcher-default/` | <https://github.com/pedrorigon/fletcher-mixed-precision> (privado) | `93dd120bc917f1d674f651f8cc9de06ffc109a23` | não declarada | base FP32 do Fletcher (`kernel_propagate`, política `Fp32`) e referência de regressão de `src/fletcher/` |

## Integridade
- [`manifests/rodinia_3.1.sha256`](manifests/rodinia_3.1.sha256): SHA-256 de cada arquivo no commit fixado.
- [`manifests/fletcher-mixed-precision.sha256`](manifests/fletcher-mixed-precision.sha256): idem para os 38
  arquivos de `fletcher-default/` (extraídos com `git archive` do commit e conferidos com os blobs do Git).
- [`verify_sources.sh`](verify_sources.sh): confere as cópias com o manifesto (sai com erro se algo divergir;
  também é o teste CTest `third_party_pristine`). Com `--fetch-missing`, baixa do commit exato os dados
  grandes não versionados (`data/hotspot3D/*_512x*`, ~93 MB) e só os aceita se o hash conferir.

## Subconjunto incorporado do Rodinia
`LICENSE`, `README`, `common/` (configuração de make original), `cuda/hotspot3D/` (fontes, Makefile e scripts,
sem o binário e os logs do repositório), `openmp/hotspot3D/` (versão CPU de referência do benchmark) e
`data/hotspot3D/` (apenas `*_64x8` versionados).

## Fletcher incorporado
Diretório `fletcher-default/` inteiro, no commit fixado, indicado pelo usuário em 31/10/2026 (substitui o
`pedrorigon/fletcher_petrobras` citado na Etapa 1). É a versão de um único kernel (`kernel_propagate`, o
kernel_type 11 do `fletcher-baseline` do mesmo repositório) com a política de precisão de
`include/precision.hpp`; segundo a mensagem do commit, `Fp32` reproduz o baseline bit a bit. As outras
árvores do repositório (`fletcher-baseline/`, `fletcher-opt/`) não foram incorporadas.

## Citação exigida pela licença do Rodinia
Ao publicar resultados, citar ao menos: S. Che, M. Boyer, J. Meng, D. Tarjan, J. W. Sheaffer, S.-H. Lee e
K. Skadron, “Rodinia: A Benchmark Suite for Heterogeneous Computing”, IISWC 2009 (demais referências no
`LICENSE`). O código derivado em `src/hotspot3d/` mantém o aviso de copyright da University of Virginia.
