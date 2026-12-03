#!/usr/bin/env python3
"""V11b · Apply the registered block shape rule (DEC-083) to one GPU's tuning run.

Usage: block-shape-select.py --gpu NAME --output DIR ATTEMPT [ATTEMPT ...]

Each ATTEMPT is a published session attempt directory of validations/block-shape-tuning on one GPU. The script reads
every trial's stencil/runs.csv and, per application and strategy, compares each shape with the original shape of the
same replicate. It writes selection.csv, one row per shape with its ratios and eligibility, and tuned.json, the GPU's
entry for the tuned table of applications/integration/block-shapes.json. The rule is the one registered in
validations/block-shape-tuning/protocolo.qmd: only valid attempts in all three replicates and a final state bitwise
equal to the original's make a shape eligible; the lowest median ratio wins; it replaces the original only with a
median ratio of at most 0.98 and every replicate below 1.
"""
import argparse
import csv
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
REPLICATES = (1, 2, 3)
MAX_MEDIAN_RATIO = 0.98


def valid_rows(attempts: list[Path]) -> dict[tuple, dict]:
    rows = {}
    for attempt in attempts:
        for runs in sorted(attempt.glob("artifacts/trials/*/stencil/runs.csv")):
            with runs.open(newline="") as stream:
                accepted = [row for row in csv.DictReader(stream) if row.get("valid") == "True"]
            for row in accepted[-1:]:
                key = (row["application"], row["strategy_id"], row["block_shape"], int(row["replicate"]))
                if key in rows:
                    raise SystemExit(f"Two valid attempts for {key}")
                rows[key] = row
    return rows


def select(rows: dict[tuple, dict], catalog: dict) -> tuple[list[dict], dict]:
    table, tuned = [], {}
    pairs = sorted({key[:2] for key in rows})
    for app, strategy in pairs:
        original = catalog["original"][app]
        base = {r: rows.get((app, strategy, original, r)) for r in REPLICATES}
        candidates = []
        for shape in [item["id"] for item in catalog["grid"][app]]:
            runs = {r: rows.get((app, strategy, shape, r)) for r in REPLICATES}
            entry = {"application": app, "strategy_id": strategy, "block_shape": shape}
            if any(runs[r] is None or base[r] is None for r in REPLICATES):
                table.append(dict(entry, eligible=False, reason="missing_valid_replicate"))
                continue
            ratios = [float(runs[r]["kernel_time_per_sim_s"]) / float(base[r]["kernel_time_per_sim_s"]) for r in REPLICATES]
            identical = runs[1].get("final_state_sha256") and runs[1]["final_state_sha256"] == base[1].get("final_state_sha256")
            entry.update(ratio_r1=ratios[0], ratio_r2=ratios[1], ratio_r3=ratios[2],
                         median_ratio=statistics.median(ratios), max_ratio=max(ratios),
                         final_state_identical=bool(identical))
            if not identical:
                table.append(dict(entry, eligible=False, reason="final_state_differs"))
                continue
            table.append(dict(entry, eligible=True, reason=""))
            candidates.append(entry)
        if not any(entry["block_shape"] == original for entry in candidates):
            raise SystemExit(f"{app}/{strategy}: the original shape has no three valid replicates")
        best = min(candidates, key=lambda entry: entry["median_ratio"])  # min keeps the first, so ties keep grid order
        adopt = best["median_ratio"] <= MAX_MEDIAN_RATIO and best["max_ratio"] < 1
        tuned.setdefault(app, {})[strategy] = best["block_shape"] if adopt else original
    return table, tuned


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gpu", required=True, help="GPU model name, as nvidia-smi reports it")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("attempts", type=Path, nargs="+")
    args = parser.parse_args()
    catalog = json.loads((ROOT / "applications/integration/block-shapes.json").read_text())
    table, tuned = select(valid_rows(args.attempts), catalog)
    args.output.mkdir(parents=True, exist_ok=False)
    fields = ["application", "strategy_id", "block_shape", "eligible", "reason", "median_ratio", "max_ratio",
              "ratio_r1", "ratio_r2", "ratio_r3", "final_state_identical"]
    with (args.output / "selection.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    (args.output / "tuned.json").write_text(json.dumps({args.gpu: tuned}, indent=2) + "\n")


if __name__ == "__main__":
    main()
