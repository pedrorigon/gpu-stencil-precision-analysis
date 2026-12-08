#!/usr/bin/env python3
"""Escreve applications/integration/implementations.json: as implementações das estratégias ativas do catálogo, por
aplicação, como domínio do parâmetro implementation_id dos manifestos (desenhos que fixam a implementação, como o
fatorial da Etapa 3 com as três implementações do FP64 por INT8). Uso: write_implementations.py [--check]"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "applications/integration/strategy-catalog.json"
OUTPUT = ROOT / "applications/integration/implementations.json"


def derived():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    applications = {}
    for app, strategies in catalog["applications"].items():
        rows = [{"id": binary["id"], "strategy_id": strategy["id"]}
                for strategy in strategies if strategy.get("active", True) for binary in strategy["implementations"]]
        ids = [row["id"] for row in rows]
        assert len(ids) == len(set(ids)), f"{app}: implementação repetida entre estratégias ativas"
        applications[app] = sorted(rows, key=lambda row: row["id"])
    return {"schema": "stencil-implementations/1",
            "description": "Derivado de strategy-catalog.json por applications/integration/tools/write_implementations.py",
            "applications": applications}


if __name__ == "__main__":
    text = json.dumps(derived(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        sys.exit(0 if OUTPUT.read_text(encoding="utf-8") == text else 1)
    OUTPUT.write_text(text, encoding="utf-8")
