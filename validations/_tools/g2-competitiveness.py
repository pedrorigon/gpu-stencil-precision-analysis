#!/usr/bin/env python3
"""G2 (DEC-080) · Fraction of the measured ceiling each X6 cell reaches, from the R5 runs and the GPU ceilings.

For every node, application, strategy and workload, the effective bandwidth is the minimum traffic per cell update
(`mem_min_bytes_per_update`) times the updates over the kernel time per simulation, median over the valid R5 trials.
A cell whose active device bytes fit in L2 is compared with the measured L2 ceiling, any other with the DRAM ceiling;
each ceiling is the larger of the copy and triad figures of gpu-ceilings.cu. With a Fletcher profile of the node, the
table adds the measured DRAM traffic rate and the busiest units, which name the mechanism of a cell below 70%.

    g2-competitiveness.py --ceilings tupi2=DIR --ceilings grace2=DIR --snapshot tupi2=DIR --snapshot grace2=DIR \\
        [--profile tupi2=DIR ...] --out DIR
"""

import argparse
import csv
import json
from pathlib import Path
import statistics

THRESHOLD = 0.70
UNITS = {  # profile column -> label of the unit it measures, as a fraction of its peak
    "dram__throughput.avg.pct_of_peak_sustained_elapsed": "DRAM",
    "lts__throughput.avg.pct_of_peak_sustained_elapsed": "L2",
    "l1tex__throughput.avg.pct_of_peak_sustained_active": "L1/textura",
    "sm__inst_executed_pipe_lsu.avg.pct_of_peak_sustained_active": "LSU",
    "sm__pipe_fp64_cycles_active.avg.pct_of_peak_sustained_active": "pipeline FP64",
    "sm__pipe_fma_cycles_active.avg.pct_of_peak_sustained_active": "pipeline FMA",
    "sm__pipe_alu_cycles_active.avg.pct_of_peak_sustained_active": "pipeline ALU",
    "sm__inst_issued.avg.pct_of_peak_sustained_active": "emissão",
    "sm__throughput.avg.pct_of_peak_sustained_elapsed": "SM",
}


def pairs(values):
    out = {}
    for value in values:
        node, sep, path = value.partition("=")
        if not sep or node in out:
            raise SystemExit(f"expected one NODE=PATH per node: {value}")
        out[node] = Path(path)
    return out


def ceilings(directory):
    document = json.loads((directory / "ceilings.json").read_text())
    rates = {row["name"]: row["rate"] for row in document["results"]}
    return {"dram": max(rates["dram_copy"], rates["dram_triad"]), "l2": max(rates["l2_copy"], rates["l2_triad"]),
            "fp32": rates["fp32_fma"], "fp64": rates["fp64_fma"], "device": document["device"]}


def cells(snapshot):
    rows = [row for row in csv.DictReader((snapshot / "native/runs_all.csv").open())
            if row["valid"] == "True" and row["final_attempt"] == "True"]
    grouped = {}
    for row in rows:
        grouped.setdefault((row["application"], row["precision"], row["workload_id"]), []).append(row)
    for key, group in sorted(grouped.items()):
        bandwidth = statistics.median(float(r["mem_min_bytes_per_update"]) * float(r["cell_updates"]) /
                                      float(r["kernel_time_per_sim_s"]) for r in group)
        active = float(group[0]["mem_app_device_bytes"])
        l2 = float(group[0]["gpu_l2_cache_bytes"])
        clocks = [float(r["nvml_sm_clock_mean_mhz"]) for r in group if r.get("nvml_sm_clock_mean_mhz")]
        yield key, {"trials": len(group), "bandwidth": bandwidth, "active_bytes": active, "l2_bytes": l2,
                    "sm_clock_mhz": statistics.median(clocks) if clocks else ""}


def duration_seconds(label_dir, value):
    """Read the unit of gpu__time_duration from the units row of the raw page (Nsight prints ns)."""
    with (label_dir / "counters.csv").open() as stream:
        reader = csv.reader(stream)
        header = next(reader)
        units = next(reader)
    unit = dict(zip(header, units)).get("gpu__time_duration.sum", "nsecond")
    scale = {"ns": 1e-9, "nsecond": 1e-9, "us": 1e-6, "usecond": 1e-6, "ms": 1e-3, "msecond": 1e-3, "s": 1.0,
             "second": 1.0}
    return value * scale[unit]


def number(row, column):
    value = row.get(column)
    return float(value) if value not in (None, "") else None


def profiles(directory):
    out = {}
    for row in csv.DictReader((directory / "profile-summary.csv").open()):
        label_dir = directory / f"{row['workload_id']}-{row['precision']}"
        application = "fletcher" if row["workload_id"].startswith("fl-") else "hotspot3d"
        seconds = duration_seconds(label_dir, float(row["gpu__time_duration.sum"]))
        traffic = float(row["dram__bytes_read.sum"]) + float(row["dram__bytes_write.sum"])
        busy = sorted(((float(row[column]), label) for column, label in UNITS.items() if row.get(column) not in (None, "")),
                      reverse=True)
        l2 = number(row, "lts__t_bytes.sum")
        dfma, ffma = number(row, "smsp__sass_thread_inst_executed_op_dfma_pred_on.sum"), \
            number(row, "smsp__sass_thread_inst_executed_op_ffma_pred_on.sum")
        out[(application, row["precision"], row["workload_id"])] = {
            "dram_measured_bandwidth": traffic / seconds, "l2_measured_bandwidth": l2 / seconds if l2 else None,
            "fp64_fma_rate": 2 * dfma / seconds if dfma else None, "fp32_fma_rate": 2 * ffma / seconds if ffma else None,
            "busiest_unit": busy[0][1] if busy else "", "busiest_pct": busy[0][0] if busy else "",
            "units": {label: value for value, label in busy}}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ceilings", action="append", default=[])
    parser.add_argument("--snapshot", action="append", default=[])
    parser.add_argument("--profile", action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    measured = {node: ceilings(path) for node, path in pairs(args.ceilings).items()}
    snapshots = pairs(args.snapshot)
    profiled = {}
    for value in args.profile:  # several profiles of one node (one per application) merge
        node, sep, path = value.partition("=")
        if not sep:
            raise SystemExit(f"expected NODE=PATH: {value}")
        profiled.setdefault(node, {}).update(profiles(Path(path)))
    if set(snapshots) != set(measured):
        raise SystemExit("every snapshot node needs its measured ceilings")
    table = []
    for node, snapshot in sorted(snapshots.items()):
        ceiling = measured[node]
        for (application, precision, workload), cell in cells(snapshot):
            resident = cell["active_bytes"] <= cell["l2_bytes"]
            kind = "l2" if resident else "dram"
            fraction = cell["bandwidth"] / ceiling[kind]
            profile = profiled.get(node, {}).get((application, precision, workload), {})
            row = {"node": node, "application": application, "precision": precision, "workload_id": workload,
                   "trials": cell["trials"], "sm_clock_mhz": cell["sm_clock_mhz"],
                   "active_mib": round(cell["active_bytes"] / 2**20, 1), "resource": kind.upper(),
                   "effective_gbs": round(cell["bandwidth"] / 1e9, 1), "ceiling_gbs": round(ceiling[kind] / 1e9, 1),
                   "fraction": round(fraction, 3), "meets_70pct": fraction >= THRESHOLD}
            if profile:
                dram = profile["dram_measured_bandwidth"]
                row.update(dram_measured_gbs=round(dram / 1e9, 1), dram_measured_fraction=round(dram / ceiling["dram"], 3))
                if profile["l2_measured_bandwidth"]:
                    l2 = profile["l2_measured_bandwidth"]
                    row.update(l2_measured_gbs=round(l2 / 1e9, 1), l2_measured_fraction=round(l2 / ceiling["l2"], 3))
                for kind in ("fp64", "fp32"):
                    rate = profile[f"{kind}_fma_rate"]
                    if rate:
                        row.update({f"{kind}_fma_gflops": round(rate / 1e9, 1),
                                    f"{kind}_fma_fraction": round(rate / ceiling[kind], 3)})
                row.update(busiest_unit=profile["busiest_unit"], busiest_unit_pct=profile["busiest_pct"],
                           units_pct=json.dumps(profile["units"], ensure_ascii=False))
            table.append(row)
    args.out.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in table for key in row))
    with (args.out / "g2-competitividade.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    summary = {node: {key: (value / 1e9 if key != "device" else value) for key, value in ceiling.items()}
               for node, ceiling in measured.items()}
    (args.out / "tetos.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"cells": len(table), "meet_70pct": sum(row["meets_70pct"] for row in table),
                      "ceilings_gb_or_gflop_s": summary}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
