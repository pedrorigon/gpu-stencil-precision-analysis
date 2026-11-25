"""Resolve a scientific strategy to an implementation in the frozen catalogue."""

from functools import lru_cache
import json
from pathlib import Path
import re

CATALOG = Path(__file__).with_name("strategy-catalog.json")
SCHEMA = "stencil_strategy_registry/2"


@lru_cache(maxsize=None)
def strategies(path=CATALOG):
    with open(path, encoding="utf-8") as stream:
        catalogue = json.load(stream)
    if catalogue["schema"] != SCHEMA:
        raise ValueError("Unsupported strategy catalogue schema")
    indexed = {}
    for application, entries in catalogue["applications"].items():
        implementation_ids = set()
        for strategy in entries:
            name = strategy["id"]
            key = application, name
            if key in indexed or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
                raise ValueError(f"Invalid or repeated strategy: {application}/{name}")
            ids = [item["id"] for item in strategy["implementations"]]
            if len(set(ids)) != len(ids) or implementation_ids.intersection(ids):
                raise ValueError(f"Repeated implementation in {application}/{name}")
            if strategy["default_implementation"] not in ids:
                raise ValueError(f"Missing default implementation in {application}/{name}")
            indexed[key] = strategy
            implementation_ids.update(ids)
    return indexed


def resolve(application, name, implementation=None, path=CATALOG):
    strategy = strategies(path).get((application, name))
    if strategy is None or not strategy["active"]:
        raise ValueError(f"Unknown or inactive strategy: {application}/{name}")
    implementation = implementation or strategy["default_implementation"]
    for binary in strategy["implementations"]:
        if binary["id"] == implementation:
            return strategy, binary
    raise ValueError(f"Implementation {implementation} does not belong to {application}/{name}")
