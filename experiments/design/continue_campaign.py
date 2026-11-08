#!/usr/bin/env python3
"""Desenho de continuação de uma campanha interrompida (docs/06, DEC-030): as linhas do desenho original que ainda não
rodaram, só nas malhas em que todas as estratégias cabem na GPU.

Nada do que já rodou é repetido nem apagado: a campanha original continua na sua pasta, e a análise junta as duas. A ordem
aleatória é a do desenho original, sem as linhas retiradas, e por isso continua aleatória. run_order é renumerado de 1 a N,
como o executor exige; `source_run_order` guarda o número original, e `design_row` continua identificando a célula.

Grava <saída>.csv, <saída>.meta.json (origens, hashes, filtro e contagens) e <saída>.cut.csv (as linhas retiradas).
Só usa a biblioteca padrão: roda no nó, fora do contêiner.

Uso: continue_campaign.py --design D.csv --runs runs.csv --limit hotspot3d=984 --limit fletcher=536 --output saida
"""
import argparse
import collections
import csv
import datetime
import hashlib
import json
import os
import re
import sys


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def cubic_size(workload_id):
    """N das malhas cúbicas da varredura; None nos workloads do estudo principal, que cabem em todas as estratégias."""
    m = re.match(r"(?:fl-tti|hs3d)-c(\d+)(?:-|$)", workload_id)
    return int(m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", required=True)
    ap.add_argument("--runs", required=True, help="runs.csv da campanha original")
    ap.add_argument("--limit", action="append", required=True, metavar="APLICAÇÃO=N", help="maior malha cúbica válida")
    ap.add_argument("--output", required=True, help="caminho de saída, sem extensão")
    args = ap.parse_args()

    limits = {}
    for item in args.limit:
        app, sep, value = item.partition("=")
        if not sep:
            raise SystemExit("--limit espera APLICAÇÃO=N")
        limits[app] = int(value)

    with open(args.design, newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        design = list(reader)
    design.sort(key=lambda r: int(r["run_order"]))
    with open(args.runs, newline="") as f:
        done_rows = list(csv.DictReader(f))
    done = {r["run_order"] for r in done_rows}
    unknown = done - {r["run_order"] for r in design}
    if unknown:
        raise SystemExit(f"runs.csv tem linhas fora do desenho: {sorted(unknown)[:5]}")
    apps = {r["application"] for r in design}
    if apps - set(limits):
        raise SystemExit(f"falta --limit para: {sorted(apps - set(limits))}")

    keep, cut = [], []
    for r in design:
        if r["run_order"] in done:
            continue
        n = cubic_size(r["workload_id"])
        (keep if n is None or n <= limits[r["application"]] else cut).append(r)
    if not keep:
        raise SystemExit("nenhuma linha a executar")

    out_fields = fields + ["source_run_order"]
    with open(args.output + ".csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=out_fields)
        wr.writeheader()
        for i, r in enumerate(keep, 1):
            wr.writerow(dict(r, run_order=i, source_run_order=r["run_order"]))
    with open(args.output + ".cut.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=fields)
        wr.writeheader()
        wr.writerows(cut)

    count = lambda rows: {f"{app}, replicação {rep}": n for (app, rep), n in sorted(collections.Counter((r["application"], r["replicate"]) for r in rows).items())}  # noqa: E731
    meta = {
        "generator": "experiments/design/continue_campaign.py",
        "generator_sha256": sha256(os.path.abspath(__file__)),
        "status": "pedido do usuário em 08/11/2026 (docs/06, DEC-030)",
        "source_design": os.path.basename(args.design), "source_design_sha256": sha256(args.design),
        "source_runs": os.path.abspath(args.runs), "source_runs_sha256": sha256(args.runs),
        "source_rows_recorded": len(done_rows),
        "limits": limits,
        "rule": "linhas sem registro em runs.csv, nos workloads do estudo principal ou em malhas cúbicas com N <= limite da aplicação",
        "output_sha256": sha256(args.output + ".csv"), "cut_sha256": sha256(args.output + ".cut.csv"),
        "n_keep": len(keep), "n_cut": len(cut), "keep": count(keep), "cut": count(cut), "already_recorded": count([r for r in design if r["run_order"] in done]),
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    }
    with open(args.output + ".meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"{len(done_rows)} já registradas, {len(keep)} a executar, {len(cut)} retiradas -> {args.output}.csv")
    print(" a executar:", meta["keep"])
    print(" retiradas:", meta["cut"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
