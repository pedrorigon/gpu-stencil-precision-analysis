#!/usr/bin/env python3
"""Desenho de uma investigação dirigida (DEC-041; docs/09, seção 9): fase 4 sob demanda, numa campanha separada.

Parte da lista de investigação da análise (tables/lista_investigacao.csv de analysis/factorial/run_analysis.R: as
combinações com gatilho e os controles sorteados com a semente do plano, já decididos antes de qualquer investigação) e
gera, para um nó, uma linha por combinação e modo:
  profile          métricas do Nsight Compute dos kernels de passo;
  fields           modo validate com diagnósticos numéricos e amostras do campo, comparadas com a referência FP64;
  evolution        o mesmo, sem diagnósticos (evolução do erro);
  temporal_limits  limites de discretização temporal da carga (uma linha por carga, não por estratégia).
A semente de arredondamento de uma estratégia estocástica é a da réplica 1 do desenho fatorial (a mesma medida). A ordem
das linhas é sorteada com a semente dada, para controles e marcadas se alternarem. Grava o CSV e o .meta.json ao lado
(schema stencil_investigation/1), com o SHA-256 da lista de origem; run_investigation.py executa o desenho.

  python3 research-logbook/artifacts/designs/investigation_design.py --list results/processed/<id>/tables/lista_investigacao.csv \\
      --node tupi5 --modes profile,fields --output research-logbook/artifacts/designs/investigation_<nome>.csv
"""
import argparse
import csv
import datetime
import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MODES = ("profile", "fields", "evolution", "temporal_limits")
COLUMNS = ["run_order", "design_row", "replicate", "mode", "role", "triggers", "detail", "node", "application", "precision",
           "workload_id", "rounding_seed", "cuda_graph", "accuracy"]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def seeds_from_design(design):
    """Semente da réplica 1 de cada tratamento do desenho fatorial (aplicação, estratégia, carga)."""
    seeds = {}
    for r in read_csv(design):
        if str(r.get("replicate")) == "1":
            seeds.setdefault((r["application"], r["precision"], r["workload_id"]), r.get("rounding_seed") or "0")
    return seeds


def build_rows(listed, node, modes, seeds, seed):
    rows, seen_limits = [], set()
    for item in listed:
        if node and item.get("node") and item["node"] != node:
            continue
        key = (item["application"], item["precision"], item["workload_id"])
        for mode in modes:
            if mode == "temporal_limits":  # uma vez por carga, qualquer que seja a estratégia
                if item["workload_id"] in seen_limits:
                    continue
                seen_limits.add(item["workload_id"])
            rows.append({"mode": mode, "role": item.get("papel", ""), "triggers": item.get("gatilhos", ""),
                         "detail": item.get("detalhe", ""), "node": node or item.get("node", ""),
                         "application": item["application"],
                         "precision": "fp64" if mode == "temporal_limits" else item["precision"],
                         "workload_id": item["workload_id"], "rounding_seed": seeds.get(key, "0"), "cuda_graph": "0",
                         "accuracy": "1"})
    random.Random(seed).shuffle(rows)
    for i, r in enumerate(rows, 1):
        r.update(run_order=i, design_row=i, replicate=1)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", required=True, help="lista_investigacao.csv da análise")
    ap.add_argument("--node", help="só as combinações deste nó (a investigação roda no nó em que a anomalia apareceu)")
    ap.add_argument("--modes", default="profile,fields", help=f"lista separada por vírgula: {', '.join(MODES)}")
    ap.add_argument("--design", default=os.path.join(ROOT, "research-logbook", "artifacts", "designs", "precision_factorial.csv"),
                    help="desenho fatorial de onde vêm as sementes da réplica 1")
    ap.add_argument("--sample-fraction", type=float, default=0.02,
                    help="amostras do campo a cada esta fração dos passos (padrão 1/50, para figuras e evolução)")
    ap.add_argument("--seed", type=int, default=20261112, help="sorteio da ordem das linhas")
    ap.add_argument("--output", required=True)
    a = ap.parse_args(argv)
    modes = [m for m in a.modes.split(",") if m]
    bad = [m for m in modes if m not in MODES]
    if bad or not modes:
        ap.error(f"modos inválidos: {bad or a.modes}")
    if not 0 < a.sample_fraction <= 1:
        ap.error("--sample-fraction em (0, 1]")
    listed = read_csv(a.list)
    seeds = seeds_from_design(a.design) if os.path.exists(a.design) else {}
    rows = build_rows(listed, a.node, modes, seeds, a.seed)
    if not rows:
        sys.exit("nenhuma combinação na lista para este nó")
    with open(a.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    meta = {"generator": os.path.relpath(os.path.abspath(__file__), ROOT), "generator_sha256": sha256(os.path.abspath(__file__)),
            "output": os.path.basename(a.output), "output_sha256": sha256(a.output), "schema": "stencil_investigation/1",
            "decision": "DEC-041", "experiment": "investigation", "measurement_use": "investigation_not_performance",
            "source_list": os.path.abspath(a.list), "source_list_sha256": sha256(a.list),
            "seed_design": os.path.relpath(os.path.abspath(a.design), ROOT) if os.path.exists(a.design) else None,
            "node": a.node, "modes": modes, "order_seed": a.seed, "n_runs": len(rows),
            "accuracy_evolution": {"fraction": a.sample_fraction}, "constants": {"cuda_graph": False},
            "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
    with open(os.path.splitext(a.output)[0] + ".meta.json", "w") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"{len(rows)} linhas ({', '.join(modes)}) -> {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
