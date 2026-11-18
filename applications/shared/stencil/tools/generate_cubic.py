#!/usr/bin/env python3
"""Catálogos de malhas cúbicas (DEC-028): N = 120, 152, 184, ... (+32), independentes da GPU; o desenho
(research-logbook/artifacts/designs/precision_cubic.R) escolhe até onde ir conforme a memória de cada GPU.

HotSpot3D: N^3 células, entrada sintética. Passos: trabalho aproximadamente constante (4e10 atualizações, no mínimo 10
passos), para a região medida ter duração parecida em todos os tamanhos. O modelo é o do original: com N >= 1208, cc < 0
e o esquema explícito deixa de ser monótono; ali o passo de tempo é reduzido o mínimo necessário (dt_scale, cc = 0,1).

Fletcher: nx = ny = nz = N e absorção 16, como no original, logo sx = N + 2 (4 + 16) = 160, 192, 224, ...: múltiplos de
32. Mesmo dt e mesmo tempo simulado (0,5 s, 500 passos) em todos os tamanhos: a frente de onda é a mesma, e só o domínio cresce.
Regenerar produz arquivos idênticos.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
APPLICATIONS = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
UPDATES = 4e10
MIN_STEPS = 10


def hotspot_dt_scale(n):
    """Mesmas fórmulas de src/hotspot3d/hotspot3d_model.hpp (nx = ny = nz = n), em FP64."""
    t_chip, chip, k_si, spec, factor, max_pd, precision = 0.0005, 0.016, 100, 1.75e6, 0.5, 3.0e6, 0.001
    dx = chip / n
    dy = chip / n
    dz = t_chip / n
    cap = factor * spec * t_chip * dx * dy
    rx = dy / (2.0 * k_si * t_chip * dx)
    ry = dx / (2.0 * k_si * t_chip * dy)
    rz = dz / (k_si * dx * dy)
    dt = precision / (max_pd / (factor * t_chip * spec))
    sdc = dt / cap
    loss = 2.0 * sdc / rx + 2.0 * sdc / ry + 3.0 * sdc / rz  # cc = 1 - loss
    return 1.0 if loss < 0.9 else 0.9 / loss


def main():
    rows = []
    for n in range(120, 3001, 32):
        steps = max(MIN_STEPS, round(UPDATES / n ** 3))
        scale = hotspot_dt_scale(n)
        rows.append({"workload_id": f"hs3d-c{n}", "application": "hotspot3d", "nx": n, "ny": n, "nz": n, "steps": steps,
                     "input": "synthetic", "seed": 1, "temp_file": "", "power_file": "",
                     "dt_scale": "" if scale == 1.0 else repr(scale),
                     "description": f"Malha cúbica {n}^3 (DEC-028), {steps} passos" +
                                    ("" if scale == 1.0 else ", passo de tempo reduzido para manter cc >= 0")})
    with open(os.path.join(APPLICATIONS, "hotspot3d", "workloads", "workloads_cubic.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    rows = []
    for n in range(120, 1401, 32):
        rows.append({"workload_id": f"fl-tti-c{n}-a16-t0.5", "application": "fletcher", "nx": n, "ny": n, "nz": n, "absorb": 16,
                     "dx": 12.5, "dy": 12.5, "dz": 12.5, "dt": 0.001, "tmax": 0.5, "block_x": 32, "block_y": 8, "medium": "",
                     "snapshot_copies": 0, "description": f"Malha cúbica {n}^3 mais bordas (sx = {n + 40}; DEC-028), 500 passos"})
    with open(os.path.join(APPLICATIONS, "fletcher", "workloads", "workloads_cubic.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)


if __name__ == "__main__":
    main()
