"""Catálogo DEC-049 e resolução por aplicação. Os ids dos binários são preservados."""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

CATALOG = Path(__file__).resolve().parents[3] / "catalogs" / "strategy-catalog.json"
LEGACY = CATALOG.with_name("strategies.json")
SCHEMA = "stencil_strategy_registry/2"


@lru_cache(maxsize=None)
def indexes(path=CATALOG):
    """Lê uma revisão do catálogo e indexa a identidade e os ids de implementação."""
    with open(path, encoding="utf-8") as stream:
        data = json.load(stream)
    if data["schema"] != SCHEMA:
        raise ValueError("versão desconhecida do catálogo de estratégias")
    strategies, implementations = {}, {}
    for app, rows in data["applications"].items():
        for row in rows:
            canonical = row["id"]
            key = app, canonical
            if key in strategies or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", canonical):
                raise ValueError(f"estratégia canônica inválida ou repetida: {app}/{canonical}")
            strategies[key] = row
            ids = set()
            for implementation in row["implementations"]:
                id_ = implementation["id"]
                if (app, id_) in implementations:
                    raise ValueError(f"implementação duplicada: {app}/{id_}")
                implementations[(app, id_)] = (row, implementation)
                ids.add(id_)
            if row["default_implementation"] not in ids:
                raise ValueError(f"implementação padrão ausente: {app}/{canonical}")
    return strategies, implementations


def resolve(application, name, implementation=None, path=CATALOG):
    """Devolve estratégia e implementação. Um id antigo sempre escolhe o binário antigo."""
    strategies, implementations = indexes(path)
    key = application, name
    if implementation is None and key in implementations:
        return implementations[key]
    if key not in strategies:
        raise ValueError(f"estratégia desconhecida: {application}/{name}")
    strategy = strategies[key]
    chosen = implementation or strategy["default_implementation"]
    resolved, binary = implementations.get((application, chosen), (None, None))
    if resolved != strategy:
        raise ValueError(f"implementação {chosen} não pertence a {application}/{name}")
    return strategy, binary


def design_strategy(row):
    """Valida a identidade canônica de uma linha, mantendo precision como id executável."""
    strategy, implementation = resolve(row["application"], row["strategy_id"], row["precision"])
    expected = {
        "implementation_id": implementation["id"],
        "kernel_version": str(implementation["kernel_version"]),
        "strategy_label": strategy["label"],
    }
    for field, value in expected.items():
        if str(row.get(field, "")) != value:
            raise ValueError(f"{field} incompatível com {row['application']}/{row['strategy_id']}")
    if row.get("stochastic") is not None:
        stochastic = str(row["stochastic"]).lower() in ("1", "true")
        if stochastic != (strategy["numerical"]["rounding"] == "SR"):
            raise ValueError(f"arredondamento incompatível com {row['strategy_id']}")
    return strategy, implementation


def verify_legacy():
    source = LEGACY.read_bytes()
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if hashlib.sha256(source).hexdigest() != catalog["legacy_catalog"]["sha256"]:
        raise ValueError("o catálogo v1 difere da revisão de origem de DEC-049")
    _, implementations = indexes()
    expected = {(app, row["id"]) for app, rows in json.loads(source)["applications"].items() for row in rows}
    actual = {key for key, (_, implementation) in implementations.items() if implementation["legacy"]}
    if expected != actual:
        raise ValueError("mapeamento incompleto dos identificadores do catálogo v1")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", choices=("fletcher", "hotspot3d"))
    parser.add_argument("strategy", help="id canônico ou id histórico do binário")
    parser.add_argument("--implementation", help="implementação de uma estratégia canônica")
    parser.add_argument("--catalog", type=Path, default=CATALOG, help="catálogo do repositório ou snapshot da campanha")
    args = parser.parse_args()
    try:
        strategy, implementation = resolve(args.application, args.strategy, args.implementation, args.catalog)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps({"strategy_id": strategy["id"], "label": strategy["label"],
                      "numerical": strategy["numerical"], "implementation": implementation},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
