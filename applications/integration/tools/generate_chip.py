#!/usr/bin/env python3
"""Cargas do HotSpot3D no formato de chip do Rodinia para o desenho fatorial (DEC-041).

Oito malhas, todas com o mesmo número de passos (5.000): 512×512×8, o formato original do Rodinia, e 1024×1024×{4, 8,
16, 32, 64, 128, 256}, em que o tamanho dobra a cada carga. O modelo do original fixa as dimensões do chip (16 mm de
lado e 0,5 mm de espessura); ampliar o plano encolhe o elemento e, acima de cerca de 1.300 elementos no plano, o esquema
explícito deixa de ser estável com o passo de tempo original. Por isso o plano fica em 1024 e o tamanho cresce por
camadas: com o passo original em todas, o mesmo número de passos simula o mesmo tempo (5.000 × 1,46e-7 s = 0,73 ms).

O gerador recusa uma carga que exigiria reduzir o passo de tempo (fórmulas de generate_cubic.py, as mesmas de
applications/hotspot3d/hotspot3d_model.hpp). Entrada sintética com a semente 1, como nas demais cargas. Regenerar produz o mesmo
arquivo.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from generate_cubic import APPLICATIONS, hotspot_dt_scale  # noqa: E402

STEPS = 5000
SHAPES = [(512, 512, 8)] + [(1024, 1024, nz) for nz in (4, 8, 16, 32, 64, 128, 256)]
COLUMNS = ["workload_id", "application", "nx", "ny", "nz", "steps", "input", "seed", "temp_file", "power_file",
           "dt_scale", "description"]


def rows():
    out = []
    for nx, ny, nz in SHAPES:
        if hotspot_dt_scale(nx, ny, nz) != 1.0:
            raise SystemExit(f"{nx}x{ny}x{nz}: o passo de tempo original não é estável; carga fora do desenho")
        cells = nx * ny * nz
        out.append({"workload_id": f"hs3d-{nx}x{ny}x{nz}-s{STEPS}", "application": "hotspot3d", "nx": nx, "ny": ny,
                    "nz": nz, "steps": STEPS, "input": "synthetic", "seed": 1, "temp_file": "", "power_file": "",
                    "dt_scale": "",
                    "description": f"Chip no formato do Rodinia {nx}x{ny}x{nz} ({cells / 1e6:.1f} M células), "
                                   f"{STEPS} passos, passo de tempo original (DEC-041)"})
    return out


def main():
    path = os.path.join(APPLICATIONS, "hotspot3d", "workloads", "workloads_chip.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows())
    print(f"{len(SHAPES)} cargas -> {path}")


if __name__ == "__main__":
    main()
