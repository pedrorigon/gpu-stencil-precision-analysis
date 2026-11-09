#!/usr/bin/env python3
"""Check cross-campaign evidence without executing or modifying a solver."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", type=Path, default=Path("data/raw"))
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    names = ("fletcher-benchmark", "fletcher-advanced-benchmark",
             "hotspot-benchmark", "hotspot-advanced-benchmark",
             "fletcher-128-check", "fletcher-advanced-q-check")
    campaigns = {}
    proof = {"source_fingerprints": {}, "graph_pairs": {}, "fletcher_p_cross_checks": []}
    for name in names:
        directory = args.raw / f"precision-v2-{name}-20261109"
        start = load(directory / "source_hashes.json")
        end = load(directory / "source_hashes_end.json")
        if start != end:
            raise ValueError(f"sources changed during {name}")
        records = rows(directory / "runs.csv")
        if any(r["status"] != "ok" for r in records):
            raise ValueError(f"unsuccessful run in {name}")
        campaigns[name] = (directory, records)
        proof["source_fingerprints"][name] = {
            "unchanged": True, "files": len(start), "successful_runs": len(records),
            "raw_manifest_sha256": hashlib.sha256((directory / "MANIFEST.sha256").read_bytes()).hexdigest(),
            "contaminated_runs": sum(r["contaminated"] == "True" for r in records),
            "unknown_contamination_runs": sum(r["contaminated"] == "unknown" for r in records)}
    for name in ("fletcher-benchmark", "hotspot-benchmark"):
        _, records = campaigns[name]
        pairs = {}
        for r in records:
            key = (r["precision"], r["size"], r["replicate"])
            pairs.setdefault(key, {})[r["graph"]] = r
        for key, pair in pairs.items():
            if set(pair) != {"True", "False"}:
                raise ValueError(f"incomplete graph pair: {name}, {key}")
            if any(pair["True"][k] != pair["False"][k]
                   for k in ("rounding_seed", "binary_sha256", "final_state_sha256")):
                raise ValueError(f"graph pair differs: {name}, {key}")
        proof["graph_pairs"][name] = {
            "pairs": len(pairs), "identical_stored_states": True,
            "fields": ["p"] if name.startswith("fletcher") else ["temperature"],
            "note": "Fletcher q is checked in functional graph tests, not stored by performance runs."
                    if name.startswith("fletcher") else "Complete temperature state is compared."}
    for check, benchmark in (("fletcher-128-check", "fletcher-benchmark"),
                             ("fletcher-advanced-q-check", "fletcher-advanced-benchmark")):
        _, checks = campaigns[check]
        _, bench = campaigns[benchmark]
        for r in checks:
            matched = [b for b in bench if b["precision"] == r["precision"] and b["size"] == r["size"]]
            if not matched:
                raise ValueError(f"no benchmark counterpart for {check}: {r['precision']}")
            if any(b[k] != r[k] for b in matched for k in ("binary_sha256", "final_state_sha256")):
                raise ValueError(f"validation/benchmark differs: {check}, {r['precision']}")
            proof["fletcher_p_cross_checks"].append({
                "precision": r["precision"], "size": int(r["size"]), "steps": int(r["steps"]),
                "benchmark_replicates": len(matched), "same_binary_and_p_state": True,
                "validation_campaign": check, "benchmark_campaign": benchmark})
    proof["generator_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(proof, indent=2) + "\n")
    print(args.output)


if __name__ == "__main__":
    main()
