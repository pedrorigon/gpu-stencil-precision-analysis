#!/usr/bin/env python3
"""V14 · Check an energy counter pilot against the DEC-084 rule and summarize it by region length.

Usage: energy-counter-check.py PILOT_DIR OUTPUT_DIR

PILOT_DIR is the output of energy-counter-pilot-grace.sh (energy.csv, one directory per measured region and
MANIFEST.sha256). DEC-084 accepts energy only from regions of at least 30 s in which the NVML energy counter and the
integral of the sampled power agree within 2%. The verdict passes when every region of 30 s or more ended ok, lasted
at least 95% of the requested time and kept that agreement; shorter regions are reported, never judged. The script
also reports, as a description only, the median kernel time per simulation of each load and region length against
its 60 s regions, the SM clock range and the mean power, because under a power cap the clock settles during the
region. It writes regions.csv (one row per region), summary.csv (one row per load and length) and verdict.json.
"""
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys

MIN_REGION_S = 30.0
MAX_DISAGREEMENT_PCT = 2.0
MIN_REGION_FRACTION = 0.95
REFERENCE_S = 60.0


def number(text):
    try:
        return float(text) if text not in (None, "") else None
    except ValueError:
        return None


def verify_manifest(pilot: Path) -> str:
    manifest = pilot / "MANIFEST.sha256"
    for line in manifest.read_text().splitlines():
        digest, name = line.split(None, 1)
        if hashlib.sha256((pilot / name.lstrip("*")).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Manifest mismatch: {name}")
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


def regions(pilot: Path) -> list[dict]:
    with (pilot / "energy.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    out = []
    for row in rows:
        label = (f"{int(row['run_order']):03d}-{row['workload_id']}-{row['precision']}-"
                 f"{int(float(row['requested_s']))}s-r{row['repeat']}")
        result_path = pilot / label / "result.json"
        timing = json.loads(result_path.read_text()).get("timing", {}) if result_path.exists() else {}
        counter, integral = number(row["counter_mj"]), number(row["integral_mj"])
        requested, region = float(row["requested_s"]), number(row["region_s"])
        disagreement = 100 * (counter - integral) / integral if counter is not None and integral else None
        complete = row["status"] == "ok" and region is not None and region >= MIN_REGION_FRACTION * requested
        out.append({"run_order": int(row["run_order"]), "load": f"{row['workload_id']}/{row['precision']}",
                    "requested_s": requested, "repeat": int(row["repeat"]), "status": row["status"],
                    "region_s": region, "complete": complete, "counter_mj": counter, "integral_mj": integral,
                    "disagreement_pct": disagreement, "samples": number(row["samples"]),
                    "power_mean_w": (number(row["power_mean_mw"]) or 0) / 1000 or None,
                    "sm_clock_min_mhz": number(row["sm_clock_min"]), "sm_clock_max_mhz": number(row["sm_clock_max"]),
                    "mem_clock_min_mhz": number(row["mem_clock_min"]), "mem_clock_max_mhz": number(row["mem_clock_max"]),
                    "events": int(float(row["events"])) if row["events"] not in ("", None) else None,
                    "kernel_time_per_sim_s": number(timing.get("kernel_time_per_sim_s")),
                    "repetitions": number(timing.get("repetitions"))})
    return out


def summarize(rows: list[dict]) -> list[dict]:
    loads = sorted({row["load"] for row in rows})
    summary = []
    for load in loads:
        mine = [row for row in rows if row["load"] == load and row["complete"]]
        reference = [row["kernel_time_per_sim_s"] for row in mine
                     if row["requested_s"] == REFERENCE_S and row["kernel_time_per_sim_s"]]
        base = statistics.median(reference) if reference else None
        for length in sorted({row["requested_s"] for row in rows if row["load"] == load}):
            group = [row for row in rows if row["load"] == load and row["requested_s"] == length]
            done = [row for row in group if row["complete"]]
            gaps = [row["disagreement_pct"] for row in done if row["disagreement_pct"] is not None]
            times = [row["kernel_time_per_sim_s"] for row in done if row["kernel_time_per_sim_s"]]
            summary.append({
                "load": load, "requested_s": length, "regions": len(group), "complete": len(done),
                "disagreement_median_pct": statistics.median(gaps) if gaps else None,
                "disagreement_max_abs_pct": max(map(abs, gaps)) if gaps else None,
                "time_vs_60s": statistics.median(times) / base if times and base else None,
                "sm_clock_min_mhz": min((row["sm_clock_min_mhz"] for row in done if row["sm_clock_min_mhz"]), default=None),
                "sm_clock_max_mhz": max((row["sm_clock_max_mhz"] for row in done if row["sm_clock_max_mhz"]), default=None),
                "power_mean_w": statistics.median([row["power_mean_w"] for row in done if row["power_mean_w"]] or [0]) or None,
                "power_capped_regions": sum(1 for row in done if row["events"] is not None and row["events"] & 0x4)})
    return summary


def verdict(rows: list[dict], manifest_sha256: str) -> dict:
    judged = [row for row in rows if row["requested_s"] >= MIN_REGION_S]
    failures = [row["run_order"] for row in judged if not row["complete"] or row["disagreement_pct"] is None
                or abs(row["disagreement_pct"]) > MAX_DISAGREEMENT_PCT]
    gaps = [abs(row["disagreement_pct"]) for row in judged if row["disagreement_pct"] is not None]
    return {"rule": f"regions >= {MIN_REGION_S:g} s, |counter - integral| <= {MAX_DISAGREEMENT_PCT:g}% of the integral",
            "pass": bool(judged) and not failures, "judged_regions": len(judged), "failed_run_orders": failures,
            "max_abs_disagreement_pct": max(gaps) if gaps else None, "regions": len(rows),
            "manifest_sha256": manifest_sha256}


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(pilot: Path, output: Path) -> int:
    manifest = verify_manifest(pilot)
    rows = regions(pilot)
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output / "regions.csv", rows)
    write_csv(output / "summary.csv", summarize(rows))
    result = verdict(rows, manifest)
    (output / "verdict.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
