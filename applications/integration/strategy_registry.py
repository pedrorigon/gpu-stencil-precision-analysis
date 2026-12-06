"""Resolve a scientific strategy to an implementation in the frozen catalogue."""

from functools import lru_cache
import json
from pathlib import Path
import re

CATALOG = Path(__file__).with_name("strategy-catalog.json")
SCHEMA = "stencil_strategy_registry/2"
# /3 adds two optional implementation fields (A1 and C2 of Paper 1): `binary`, the executable when it is not the
# implementation id, and `arguments`, the options that select the variant (for example, a logical E/M format). Code that
# only knows /2 rejects a /3 catalogue instead of running the binary named by the id.
SCHEMA_ARGUMENTS = "stencil_strategy_registry/3"
SCHEMAS = (SCHEMA, SCHEMA_ARGUMENTS)


def _invocation_fields(application, name, item, arguments_allowed):
    binary, arguments = item.get("binary", item["id"]), item.get("arguments", [])
    if ("binary" in item or "arguments" in item) and not arguments_allowed:
        raise ValueError(f"Implementation binary or arguments need schema {SCHEMA_ARGUMENTS}: {application}/{name}")
    if not isinstance(binary, str) or not re.fullmatch(r"[a-z0-9]+", binary):
        raise ValueError(f"Invalid implementation binary in {application}/{name}")
    if not isinstance(arguments, list) or not all(isinstance(a, str) and a and a.strip() == a for a in arguments):
        raise ValueError(f"Invalid implementation arguments in {application}/{name}")
    return binary, tuple(arguments)


@lru_cache(maxsize=None)
def strategies(path=CATALOG):
    with open(path, encoding="utf-8") as stream:
        catalogue = json.load(stream)
    if catalogue["schema"] not in SCHEMAS:
        raise ValueError("Unsupported strategy catalogue schema")
    arguments_allowed = catalogue["schema"] == SCHEMA_ARGUMENTS
    indexed = {}
    for application, entries in catalogue["applications"].items():
        implementation_ids, invocations = set(), set()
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
            for item in strategy["implementations"]:
                invocation = _invocation_fields(application, name, item, arguments_allowed)
                if invocation in invocations:
                    raise ValueError(f"Repeated binary and arguments in {application}/{name}")
                invocations.add(invocation)
            indexed[key] = strategy
            implementation_ids.update(ids)
    return indexed


@lru_cache(maxsize=None)
def implementations(path=CATALOG):
    """Binary and arguments of every implementation, by application and implementation id."""
    return {(application, item["id"]): (item.get("binary", item["id"]), tuple(item.get("arguments", ())))
            for (application, _), strategy in strategies(path).items() for item in strategy["implementations"]}


def invocation(application, implementation, path=None):
    """Executable and options of an implementation. An id outside the catalogue keeps the historical rule: the id is
    the binary and there are no options."""
    return implementations(path or CATALOG).get((application, implementation), (implementation, ()))


def resolve(application, name, implementation=None, path=CATALOG):
    strategy = strategies(path).get((application, name))
    if strategy is None or not strategy["active"]:
        raise ValueError(f"Unknown or inactive strategy: {application}/{name}")
    implementation = implementation or strategy["default_implementation"]
    for binary in strategy["implementations"]:
        if binary["id"] == implementation:
            return strategy, binary
    raise ValueError(f"Implementation {implementation} does not belong to {application}/{name}")
