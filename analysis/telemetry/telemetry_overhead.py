"""Paired A/B of the framework's GPU telemetry (DEC-063): precision planning and the registered decision rule.

Both arms run the same frozen plan on one node, so each trial_id yields one paired log-ratio
sampled/unsampled per metric. Blocks are the resampling unit, as in docs/09.
"""

import argparse
from collections import defaultdict
import csv
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import random
import statistics

MARGIN = 0.01
CONFIDENCE = 0.94
RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261111
PLAN_SEED = 20261205
PLAN_SIMULATIONS = 20_000
PLAN_BLOCKS = (10, 20)
PLAN_NOISE_SCALES = (1.0, 3.0)
PRIMARY_METRIC = "kernel_time_per_sim_s"
SECONDARY_METRICS = ("time_total_s", "energy_region_mj")
REFERENCE_PRECISION = "fp64"
CURRENT_INTERVAL_S = 0.5
COARSER_INTERVAL_S = 1.0
OVERALL = "overall"


@dataclass(frozen=True)
class Pair:
    block: int
    application: str
    workload_id: str
    precision: str
    log_ratio: float


def treatment(row: dict) -> tuple[str, str, str]:
    return row["application"], row["workload_id"], row["precision"]


def read_runs(path: Path) -> dict[str, dict]:
    with path.open(newline="") as stream:
        return {row["reprohpc_trial"]: row for row in csv.DictReader(stream)}


def usable(row: dict | None, metric: str) -> bool:
    if row is None or row.get("valid") != "True":
        return False
    try:
        return float(row[metric]) > 0
    except (KeyError, ValueError):
        return False


def pair_trials(sampled: dict, unsampled: dict, metric: str) -> tuple[list[Pair], list[str]]:
    """Pair rows by trial_id; a trial missing, invalid or non-positive in either arm is listed, not paired."""
    pairs, excluded = [], []
    for trial in sorted(set(sampled) | set(unsampled)):
        first, second = sampled.get(trial), unsampled.get(trial)
        if not (usable(first, metric) and usable(second, metric)):
            excluded.append(trial)
            continue
        if treatment(first) != treatment(second) or first["replicate"] != second["replicate"]:
            raise ValueError(f"Arms disagree on the treatment of {trial}; they must share one frozen plan")
        ratio = math.log(float(first[metric]) / float(second[metric]))
        pairs.append(Pair(int(first["replicate"]), *treatment(first), ratio))
    return pairs, excluded


def contrast(application: str, workload: str, precision: str) -> str:
    return f"{application}/{workload}/{precision}-vs-{REFERENCE_PRECISION}"


def estimates(pairs: list[Pair]) -> dict[str, float]:
    """Mean log-ratios: overall, and each precision against fp64 within one application and workload."""
    groups = defaultdict(list)
    for pair in pairs:
        groups[(pair.application, pair.workload_id, pair.precision)].append(pair.log_ratio)
    means = {key: statistics.fmean(values) for key, values in groups.items()}
    result = {OVERALL: statistics.fmean(pair.log_ratio for pair in pairs)}
    for (application, workload, precision), mean in means.items():
        reference = means.get((application, workload, REFERENCE_PRECISION))
        if precision != REFERENCE_PRECISION and reference is not None:
            result[contrast(application, workload, precision)] = mean - reference
    return result


def block_bootstrap(pairs: list[Pair], resamples: int = RESAMPLES, seed: int = BOOTSTRAP_SEED) -> dict[str, list]:
    by_block = defaultdict(list)
    for pair in pairs:
        by_block[pair.block].append(pair)
    blocks = sorted(by_block)
    generator = random.Random(seed)
    draws = defaultdict(list)
    for _ in range(resamples):
        sample = [pair for block in generator.choices(blocks, k=len(blocks)) for pair in by_block[block]]
        for name, value in estimates(sample).items():
            draws[name].append(value)
    return draws


def interval(values: list[float], confidence: float = CONFIDENCE) -> tuple[float, float]:
    ordered = sorted(values)
    tail = (1 - confidence) / 2
    last = len(ordered) - 1
    return ordered[int(tail * last)], ordered[math.ceil((1 - tail) * last)]


def classify(low: float, high: float, margin: float = MARGIN) -> str:
    bound = math.log1p(margin)
    if -bound <= low and high <= bound:
        return "equivalent"
    if low > bound or high < -bound:
        return "material"
    return "inconclusive"


def worst_bias(intervals: dict[str, tuple[float, float]]) -> float:
    return max(abs(math.expm1(bound)) for pair in intervals.values() for bound in pair)


def decide(intervals: dict[str, tuple[float, float]], stage: int, margin: float = MARGIN) -> dict:
    """The registered rule: keep 0.5 s, move to 1 s, extend once to 20 blocks, or escalate to the user."""
    classes = {name: classify(low, high, margin) for name, (low, high) in intervals.items()}
    if all(value == "equivalent" for value in classes.values()):
        return {"classes": classes, "outcome": "equivalent", "interval_s": CURRENT_INTERVAL_S}
    if any(value == "material" for value in classes.values()):
        projected = worst_bias(intervals) * CURRENT_INTERVAL_S / COARSER_INTERVAL_S
        if projected <= margin:
            return {"classes": classes, "outcome": "material", "interval_s": COARSER_INTERVAL_S}
        return {"classes": classes, "outcome": "escalate", "interval_s": None}
    if stage == 1:
        return {"classes": classes, "outcome": "extend", "interval_s": None}
    return {"classes": classes, "outcome": "inconclusive", "interval_s": COARSER_INTERVAL_S}


def summarize(pairs: list[Pair]) -> dict[str, dict]:
    point = estimates(pairs)
    draws = block_bootstrap(pairs)
    summary = {}
    for name, value in sorted(point.items()):
        low, high = interval(draws[name])
        summary[name] = {"ratio": math.exp(value), "low": math.exp(low), "high": math.exp(high), "log": [low, high]}
    return summary


def analyze(sampled: dict, unsampled: dict, stage: int) -> dict:
    pairs, excluded = pair_trials(sampled, unsampled, PRIMARY_METRIC)
    if not pairs:
        raise ValueError(f"The arms share no usable trial for {PRIMARY_METRIC}")
    primary = summarize(pairs)
    decision = decide({name: tuple(item.pop("log")) for name, item in primary.items()}, stage)
    secondary = {}
    for metric in SECONDARY_METRICS:
        metric_pairs, _ = pair_trials(sampled, unsampled, metric)
        secondary[metric] = {name: {key: item[key] for key in ("ratio", "low", "high")}
                             for name, item in summarize(metric_pairs).items()} if metric_pairs else {}
    return {"stage": stage, "metric": PRIMARY_METRIC, "margin": MARGIN, "confidence": CONFIDENCE,
            "resamples": RESAMPLES, "seed": BOOTSTRAP_SEED, "pairs": len(pairs), "excluded": excluded,
            "estimates": primary, **decision, "secondary": secondary, "pair_records": [asdict(p) for p in pairs]}


def noise_pools(path: Path) -> dict[tuple[str, str, str], list[float]]:
    """Log deviations of each replicate from its configuration's median: the empirical between-trial noise."""
    groups = defaultdict(list)
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            groups[treatment(row)].append(float(row["time_total_s"]))
    return {key: [math.log(value / statistics.median(values)) for value in values] for key, values in groups.items()}


def simulated_estimates(pools: dict, blocks: int, scale: float, generator: random.Random) -> dict[str, float]:
    pairs = [Pair(block, *key, scale * (generator.choice(pool) - generator.choice(pool)))
             for block in range(1, blocks + 1) for key, pool in sorted(pools.items())]
    return estimates(pairs)


def plan(pools: dict, simulations: int = PLAN_SIMULATIONS, seed: int = PLAN_SEED) -> list[dict]:
    """Half-width of each estimator's central CONFIDENCE range when telemetry has no effect."""
    generator = random.Random(seed)
    rows = []
    for blocks in PLAN_BLOCKS:
        for scale in PLAN_NOISE_SCALES:
            draws = defaultdict(list)
            for _ in range(simulations):
                for name, value in simulated_estimates(pools, blocks, scale, generator).items():
                    draws[name].append(value)
            for name, values in sorted(draws.items()):
                low, high = interval(values)
                rows.append({"blocks": blocks, "noise_scale": scale, "estimand": name,
                             "halfwidth_percent": round(100 * math.expm1((high - low) / 2), 4)})
    return rows


def write_rows(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def command_plan(args) -> dict:
    rows = plan(noise_pools(args.replicates), args.simulations)
    args.into.mkdir(parents=True, exist_ok=True)
    write_rows(args.into / "plan.csv", rows)
    return {"replicates": str(args.replicates), "simulations": args.simulations, "seed": PLAN_SEED,
            "confidence": CONFIDENCE, "margin": MARGIN, "rows": rows}


def command_decide(args) -> dict:
    result = analyze(read_runs(args.sampled), read_runs(args.unsampled), args.stage)
    args.into.mkdir(parents=True, exist_ok=True)
    write_rows(args.into / "pairs.csv", result.pop("pair_records"))
    return {"sampled": str(args.sampled), "unsampled": str(args.unsampled), **result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    planning = actions.add_parser("plan", help="Expected precision from replicated tupi measurements")
    planning.add_argument("--replicates", type=Path, required=True)
    planning.add_argument("--simulations", type=int, default=PLAN_SIMULATIONS)
    decision = actions.add_parser("decide", help="Apply the registered rule to the consolidated arms")
    decision.add_argument("--sampled", type=Path, required=True)
    decision.add_argument("--unsampled", type=Path, required=True)
    decision.add_argument("--stage", type=int, choices=(1, 2), required=True)
    for action in (planning, decision):
        action.add_argument("--into", type=Path, required=True)
    args = parser.parse_args(argv)
    result = command_plan(args) if args.action == "plan" else command_decide(args)
    (args.into / f"{args.action}.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
