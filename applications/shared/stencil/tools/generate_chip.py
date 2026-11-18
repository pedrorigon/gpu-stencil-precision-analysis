#!/usr/bin/env python3
"""Cargas do HotSpot3D no formato de chip do Rodinia para o desenho v2 (DEC-041).

Oito malhas, todas com o mesmo número de passos (5.000): 512×512×8, o formato original do Rodinia, e 1024×1024×{4, 8,
16, 32, 64, 128, 256}, em que o tamanho dobra a cada carga. O modelo do original fixa as dimensões do chip (16 mm de
lado e 0,5 mm de espessura); ampliar o plano encolhe o elemento e, acima de cerca de 1.300 elementos no plano, o esquema
explícito deixa de ser estável com o passo de tempo original. Por isso o plano fica em 1024 e o tamanho cresce por
camadas: com o passo original em todas, o mesmo número de passos simula o mesmo tempo (5.000 × 1,46e-7 s = 0,73 ms).

O gerador recusa uma carga que exigiria reduzir o passo de tempo (fórmulas de generate_cubic.py, as mesmas de
src/hotspot3d/hotspot3d_model.hpp). Entrada sintética com a semente 1, como nas demais cargas. Regenerar produz o mesmo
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
        if hotspot_dt_scale_shape(nx, ny, nz) != 1.0:
            raise SystemExit(f"{nx}x{ny}x{nz}: o passo de tempo original não é estável; carga fora do desenho v2")
        cells = nx * ny * nz
        out.append({"workload_id": f"hs3d-{nx}x{ny}x{nz}-s{STEPS}", "application": "hotspot3d", "nx": nx, "ny": ny,
                    "nz": nz, "steps": STEPS, "input": "synthetic", "seed": 1, "temp_file": "", "power_file": "",
                    "dt_scale": "",
                    "description": f"Chip no formato do Rodinia {nx}x{ny}x{nz} ({cells / 1e6:.1f} M células), "
                                   f"{STEPS} passos, passo de tempo original (DEC-041)"})
    return out


def hotspot_dt_scale_shape(nx, ny, nz):
    """generate_cubic.hotspot_dt_scale é para malhas cúbicas; aqui, as mesmas fórmulas com nx, ny e nz próprios."""
    t_chip, chip, k_si, spec, factor, max_pd, precision = 0.0005, 0.016, 100, 1.75e6, 0.5, 3.0e6, 0.001
    dx, dy, dz = chip / nx, chip / ny, t_chip / nz
    cap = factor * spec * t_chip * dx * dy
    rx = dy / (2.0 * k_si * t_chip * dx)
    ry = dx / (2.0 * k_si * t_chip * dy)
    rz = dz / (k_si * dx * dy)
    dt = precision / (max_pd / (factor * t_chip * spec))
    sdc = dt / cap
    loss = 2.0 * sdc / rx + 2.0 * sdc / ry + 3.0 * sdc / rz  # cc = 1 - loss
    return 1.0 if loss < 0.9 else 0.9 / loss


def main():
    assert hotspot_dt_scale_shape(120, 120, 120) == hotspot_dt_scale(120)  # mesma fórmula nas malhas cúbicas
    path = os.path.join(APPLICATIONS, "hotspot3d", "workloads", "workloads_chip.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows())
    print(f"{len(SHAPES)} cargas -> {path}")


if __name__ == "__main__":
    main()
