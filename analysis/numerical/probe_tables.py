"""Export the diagnostic rows of an already verified stencil session."""

import json
import csv
from io import TextIOWrapper
from math import isfinite

from reprohpc.api import require

import kernel_profile
from .adequacy import SCHEMA, estimate


def member_json(archive, name):
    with archive.extractfile(name) as stream:
        return json.load(stream)


def append_probe_tables(archive, run_dir, row, members, tables):
    identity = {k: row[k] for k in ("application", "workload_id", "strategy_id", "implementation_id", "node",
                                    "session", "trial_id", "attempt", "reprohpc_accepted")}
    receipt_path = f"{run_dir}/receipt.json"
    require(receipt_path in members, f"Evidence row has no receipt: {run_dir}")
    receipt = member_json(archive, receipt_path)
    phase = row["phase"]
    require(receipt["phase"] == phase and receipt["status"] == row["status"] and
            receipt["timing_comparable"] is False, f"Evidence receipt differs from trial row: {run_dir}")
    tables["probe_receipts.csv"].append({**identity, "phase": phase, "status": receipt["status"],
                                         "reason": receipt.get("reason", "")})
    if not row["reprohpc_accepted"] or receipt["status"] != "ok":
        return
    if phase == "fields":
        increment_path = f"{run_dir}/candidate/increment_samples.csv"
        if increment_path in members:
            with TextIOWrapper(archive.extractfile(increment_path), encoding="utf-8", newline="") as stream:
                identity.update(seed=row["rounding_seed"])
                tables["increment_samples.csv"].extend({**identity, **v} for v in csv.DictReader(stream))
    elif phase == "refinement":
        data = member_json(archive, f"{run_dir}/refinement.json")
        require(data["schema"] == SCHEMA, f"Unexpected refinement schema: {run_dir}")
        for workload in data["workloads"]:
            require(workload["workload_id"] == row["workload_id"], f"Refinement workload differs from plan: {run_dir}")
            for field, comparisons in workload["fields"].items():
                tables["refinement_estimates.csv"].append({**identity, **estimate(workload, field, comparisons)})
    elif phase == "profile":
        with archive.extractfile(f"{run_dir}/ncu_raw.csv") as stream:
            launches, units = kernel_profile.parse_raw_csv(stream.read().decode("utf-8"))
        require(len(launches) == receipt["launches"] and units == receipt["units"],
                f"Profiler table differs from receipt: {run_dir}")
        for index, launch in enumerate(launches, start=1):
            for metric in kernel_profile.METRICS:
                value = kernel_profile.number(launch.get(metric))
                present = isinstance(value, float) and isfinite(value)
                tables["profile_counters.csv"].append({
                    **identity, "cache": receipt.get("cache"), "replay_mode": receipt.get("replay_mode"),
                    "launch": index, "kernel": launch.get("Kernel Name"), "metric": metric,
                    "value": value if present else None, "unit": units.get(metric, ""),
                    "reason": "" if present else "counter_missing", "point_steps": receipt.get("point_steps_per_launch"),
                    "app_device_bytes": receipt.get("app_device_bytes"), "l2_cache_bytes": receipt.get("l2_cache_bytes")})
