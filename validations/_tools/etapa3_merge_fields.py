#!/usr/bin/env python3
"""Etapa 3, desenvolvimento: junta as amostras de campo de várias rodadas (a mais recente prevalece por aplicação e
estratégia) num diretório único para validations/_tools/etapa3_fields.R. As rodadas ficam intactas.

Uso: etapa3_merge_fields.py OUT RUN_FIELDS [RUN_FIELDS ...]   (da mais antiga para a mais recente)
"""
import csv
import os
import shutil
import sys

out, runs = sys.argv[1], sys.argv[2:]
shutil.rmtree(out, ignore_errors=True)
os.makedirs(out)
rows, origin = {}, {}
for run in runs:
    for row in csv.DictReader(open(os.path.join(run, "summary.csv"))):
        key = (row["application"], row["strategy"])
        if row["strategy"] == "fp64" and key in rows:
            continue  # a referência é a mesma; fica a primeira, que as figuras de todas as rodadas usam
        rows[key] = row
        origin[key] = run
fields = sorted({k for r in rows.values() for k in r})
first = ["application", "strategy", "exit_code", "wall_s"]
with open(os.path.join(out, "summary.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=first + [k for k in fields if k not in first] + ["origin"])
    w.writeheader()
    for key in sorted(rows):
        r = dict(rows[key], origin=os.path.basename(os.path.dirname(origin[key].rstrip("/"))))
        w.writerow(r)
        src = os.path.join(origin[key], key[0], key[1])
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(out, key[0], key[1]))
print(f"{len(rows)} estratégias em {out}")
