# G2 · Competitividade do X6

Diagnóstico de 05/12/2026 para o critério G2 da DEC-080. Os brutos ficam em `.reprohpc/validations/g2-ceilings/` no
controlador e no PCAD, com manifestos idênticos nas duas cópias (`manifestos-brutos.sha256`). O `tupi2` e o `grace2`
estavam ocupados por jobs longos de outros usuários, então os tetos e os perfis rodaram no `tupi4` (RTX 4090) e no
`grace1` (L40S), com a sua aprovação. Os tetos no mesmo nó do R5 servem de confirmação: o `grace2` (`843410`, `tetos-grace2-843410.json`)
ficou a até 0,5% do `grace1` em DRAM, L2 e FP64 (FMA FP32 5,8% abaixo, numa medida de rajada); o `tupi2` (`843409`) segue na fila.

- `tetos-*.json`: saída de `validations/_tools/gpu-ceilings.cu` sob a trava do X6 (job `843419` no `tupi4`, `843420`
  no `grace1`). No `tupi4`, a GPU sustentou 2.655 MHz com o par de 2.790/10.251 MHz pedido, sem evento registrado; no
  `grace1`, 2.490/9.001 MHz. As medidas duram milissegundos: são tetos de rajada, não de regime.
- `perfil-*.csv`: medianas de três lançamentos por célula, perfil Nsight sob a mesma trava no `tupi4`
  (`843422` no Fletcher, `843423` no HotSpot3D), com os binários testados do R5 `fb90c22b`.
- `g2-competitividade.csv` e `tetos.json`: saída de `validations/_tools/g2-competitiveness.py` com os snapshots do R5
  (`9dad772c…` no `tupi2`, `a4523691…` no `grace2`). A coluna `fraction` usa o tráfego mínimo por atualização; as
  colunas `*_measured_*` usam o tráfego e as instruções contadas pelo Nsight.
