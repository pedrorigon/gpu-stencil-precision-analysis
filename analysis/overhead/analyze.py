#!/usr/bin/env python3
"""Equivalence of direct execution and ReproHPC from the paired blocks of the overhead protocol.

Each block holds two sessions of the direct arm D and two of one ReproHPC arm, in ABBA or BAAB order. The block's log
ratio is the mean log outcome of the ReproHPC arm minus that of D for the same class and duration, which cancels a
linear drift. Every interval, including dispersion, dose-response and post-checkpoint, resamples allocations and
then the blocks or rows within them, since rows of one allocation share its state. Margins follow the proposal: 1% for GPU kernel
time, 2% for CPU and total time; the robust CV ratio's upper bound must stay at or below 1.10 and the p99 ratio at or
below 1.03; the dose-response slope must be compatible with zero; rows right after a checkpoint stay within 1%.
"""

import argparse
import csv
import json
import math
from pathlib import Path
import random
import statistics

GPU_CLASSES = {"gpu-long", "gpu-launch", "h2d"}
SAMPLING_HZ = {"R0": 0.0, "R1": 2.0, "R2": 10.0}
MARGINS = {"kernel": 0.01, "cpu": 0.02, "total": 0.02}
CV_UPPER, P99_UPPER, POST_CHECKPOINT_MARGIN = 1.10, 1.03, 0.01
CONFIDENCE, RESAMPLES, SEED = 0.90, 10_000, 20261125


def number(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def outcomes(row: dict) -> dict[str, float]:
    """The application timer (CUDA events for GPU classes) and the outer wall time of one accepted row."""
    values = {"total": number(row["outer_s"])}
    values["kernel" if row["class"] in GPU_CLASSES else "cpu"] = number(
        row["device_s"] if row["class"] in GPU_CLASSES else row["elapsed_s"])
    return {name: value for name, value in values.items() if value is not None}


def paired_blocks(rows: list[dict]) -> dict[tuple, list[dict]]:
    """Per (arm, class, duration, outcome), one entry per block with its allocation and log ratio."""
    cells: dict[tuple, dict[str, list[float]]] = {}
    for row in rows:
        if row["status"] != "ok":
            continue
        for name, value in outcomes(row).items():
            key = (row["allocation"], row["block"], row["class"], row["duration_s"], name)
            cells.setdefault(key, {}).setdefault(row["arm"], []).append(math.log(value))
    pairs: dict[tuple, list[dict]] = {}
    for (allocation, block, name, duration, outcome), arms in cells.items():
        direct = arms.get("D")
        for arm, values in arms.items():
            if arm == "D" or not direct:
                continue
            pairs.setdefault((arm, name, duration, outcome), []).append(
                {"allocation": allocation, "block": block, "log_ratio": statistics.fmean(values) - statistics.fmean(direct)})
    return pairs


def by_allocation(items: list, allocation=lambda item: item["allocation"]) -> dict[str, list]:
    groups: dict[str, list] = {}
    for item in items:
        groups.setdefault(allocation(item), []).append(item)
    return groups


def resample(groups: dict[str, list], generator: random.Random) -> list:
    """Allocations with replacement, then the items of each drawn allocation with replacement."""
    names = sorted(groups)
    sample = []
    for allocation in (generator.choice(names) for _ in names):
        items = groups[allocation]
        sample.extend(generator.choice(items) for _ in items)
    return sample


def hierarchical_means(entries: list[dict], generator: random.Random, resamples: int) -> list[float]:
    groups = {name: [entry["log_ratio"] for entry in items] for name, items in by_allocation(entries).items()}
    return [statistics.fmean(resample(groups, generator)) for _ in range(resamples)]


def interval(values: list[float], confidence: float = CONFIDENCE) -> tuple[float, float]:
    ordered = sorted(values)
    tail = (1 - confidence) / 2
    low = ordered[int(math.floor(tail * (len(ordered) - 1)))]
    high = ordered[int(math.ceil((1 - tail) * (len(ordered) - 1)))]
    return low, high


def robust_cv(values: list[float]) -> float:
    median = statistics.median(values)
    return 1.4826 * statistics.median(abs(value - median) for value in values) / median


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    low, high = int(math.floor(position)), int(math.ceil(position))
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def dispersion(rows: list[dict], arm: str, name: str, duration: str, outcome: str, generator: random.Random,
               resamples: int) -> dict:
    measured = [(row["allocation"], row["arm"], value) for row in rows
                if row["status"] == "ok" and row["class"] == name and row["duration_s"] == duration
                and row["arm"] in ("D", arm) for key, value in outcomes(row).items() if key == outcome]
    observed = {group: [value for _, member, value in measured if member == group] for group in ("D", arm)}
    if min(len(values) for values in observed.values()) < 3:
        return {"cv_ratio": None, "cv_upper": None, "p99_ratio": None}
    # Both arms of a drawn allocation enter together: D and the ReproHPC arm share that allocation's state.
    groups = {allocation: [(member, value) for _, member, value in items]
              for allocation, items in by_allocation(measured, lambda item: item[0]).items()}
    ratios = []
    for _ in range(resamples):
        sample = {group: [] for group in observed}
        for allocation in (generator.choice(sorted(groups)) for _ in groups):
            for group in observed:
                values = [value for member, value in groups[allocation] if member == group]
                sample[group].extend(generator.choice(values) for _ in values)
        if min(len(values) for values in sample.values()) >= 3 and robust_cv(sample["D"]) > 0:
            ratios.append(robust_cv(sample[arm]) / robust_cv(sample["D"]))
    cv_direct = robust_cv(observed["D"])
    return {"cv_ratio": robust_cv(observed[arm]) / cv_direct if cv_direct > 0 else None,
            "cv_upper": interval(ratios)[1] if ratios else None,
            "p99_ratio": percentile(observed[arm], 0.99) / percentile(observed["D"], 0.99)}


def analyze(rows: list[dict], resamples: int = RESAMPLES, seed: int = SEED) -> dict:
    generator = random.Random(seed)
    table = []
    pairs = paired_blocks(rows)
    for (arm, name, duration, outcome), entries in sorted(pairs.items()):
        means = hierarchical_means(entries, generator, resamples)
        low, high = interval(means)
        margin = MARGINS[outcome]
        estimate = statistics.fmean(entry["log_ratio"] for entry in entries)
        result = {"arm": arm, "class": name, "duration_s": duration, "outcome": outcome, "blocks": len(entries),
                  "allocations": len({entry["allocation"] for entry in entries}), "ratio": math.exp(estimate),
                  "ci_low": math.exp(low), "ci_high": math.exp(high), "margin": margin,
                  "equivalent": 1 - margin <= math.exp(low) and math.exp(high) <= 1 + margin,
                  **dispersion(rows, arm, name, duration, outcome, generator, resamples)}
        result["dispersion_acceptable"] = (result["cv_upper"] is not None and result["cv_upper"] <= CV_UPPER
                                           and result["p99_ratio"] <= P99_UPPER)
        table.append(result)
    return {"confidence": CONFIDENCE, "resamples": resamples, "seed": seed, "pairs": table,
            "dose_response": dose_response(pairs, generator, resamples),
            "post_checkpoint": post_checkpoint(rows, generator, resamples)}


def dose_response(pairs: dict, generator: random.Random, resamples: int) -> list[dict]:
    """Slope of the log ratio against the framework sampling rate across R0, R1 and R2, per class, duration, outcome."""
    results = []
    cells = sorted({key[1:] for key in pairs})
    for name, duration, outcome in cells:
        points = [(SAMPLING_HZ[arm], entry["log_ratio"], entry["allocation"]) for arm in SAMPLING_HZ
                  for entry in pairs.get((arm, name, duration, outcome), [])]
        if len({rate for rate, _, _ in points}) < 2:
            continue

        def slope(sample):
            mean_x = statistics.fmean(rate for rate, _, _ in sample)
            mean_y = statistics.fmean(value for _, value, _ in sample)
            spread = sum((rate - mean_x) ** 2 for rate, _, _ in sample)
            return sum((rate - mean_x) * (value - mean_y) for rate, value, _ in sample) / spread if spread else 0.0

        groups = by_allocation(points, lambda point: point[2])
        slopes = [slope(resample(groups, generator)) for _ in range(resamples)]
        low, high = interval(slopes)
        results.append({"class": name, "duration_s": duration, "outcome": outcome, "slope_per_hz": slope(points),
                        "ci_low": low, "ci_high": high, "compatible_with_zero": low <= 0 <= high})
    return results


def post_checkpoint(rows: list[dict], generator: random.Random, resamples: int) -> list[dict]:
    """Rows that follow a checkpoint commit against the direct arm of the same block, class and duration."""
    direct: dict[tuple, list[float]] = {}
    for row in rows:
        if row["arm"] == "D" and row["status"] == "ok":
            for name, value in outcomes(row).items():
                direct.setdefault((row["allocation"], row["block"], row["class"], row["duration_s"], name), []).append(
                    math.log(value))
    ratios: dict[tuple, list[float]] = {}
    for row in rows:
        if row["arm"] == "D" or row["status"] != "ok" or str(row.get("after_checkpoint")).lower() != "true":
            continue
        for name, value in outcomes(row).items():
            baseline = direct.get((row["allocation"], row["block"], row["class"], row["duration_s"], name))
            if baseline:
                ratios.setdefault((row["arm"], name), []).append(
                    (row["allocation"], math.log(value) - statistics.fmean(baseline)))
    results = []
    for (arm, outcome), entries in sorted(ratios.items()):
        values = [value for _, value in entries]
        groups = {allocation: [value for _, value in items]
                  for allocation, items in by_allocation(entries, lambda entry: entry[0]).items()}
        means = [statistics.fmean(resample(groups, generator)) for _ in range(resamples)]
        low, high = interval(means)
        results.append({"arm": arm, "outcome": outcome, "rows": len(values), "ratio": math.exp(statistics.fmean(values)),
                        "ci_low": math.exp(low), "ci_high": math.exp(high),
                        "within_margin": 1 - POST_CHECKPOINT_MARGIN <= math.exp(low)
                        and math.exp(high) <= 1 + POST_CHECKPOINT_MARGIN})
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, nargs="+", help="results.csv of each allocation")
    parser.add_argument("--into", type=Path, required=True)
    parser.add_argument("--resamples", type=int, default=RESAMPLES)
    args = parser.parse_args()
    rows = [row for path in args.results for row in csv.DictReader(path.open(encoding="utf-8"))]
    summary = analyze(rows, args.resamples)
    args.into.mkdir(parents=True, exist_ok=False)
    (args.into / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    with (args.into / "pairs.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary["pairs"][0]) if summary["pairs"] else ["arm"],
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary["pairs"])
    print(json.dumps({"pairs": len(summary["pairs"]), "equivalent": sum(item["equivalent"] for item in summary["pairs"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
