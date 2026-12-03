#!/usr/bin/env python3
"""V12 · Compare one smoke block under the fixed lock and under the power budget (DEC-081, proposal).

Usage: power-budget-compare.py FIXED_ATTEMPT BUDGET_ATTEMPT OUTPUT_DIR

Each ATTEMPT is a published session attempt directory (sessions/NNNN/attempt-NNNN) of the same 18-row design. The
script writes treatments.csv, one row per treatment with each regime's accepted attempt, and calibration.json, each
regime's lock and the rows that set it. It summarizes only: the smokes are automation validation, one replicate per
treatment, so differences between regimes are descriptive and confirm nothing.
"""
import csv
import json
import sys
from pathlib import Path

KEYS = ("application", "workload_id", "strategy_id")
COLUMNS = ("status", "valid", "invalid_reasons", "attempt", "kernel_time_per_sim_s", "nvml_sm_clock_min_mhz",
           "nvml_sm_clock_max_mhz", "nvml_mem_clock_min_mhz", "nvml_mem_clock_max_mhz", "nvml_power_mean_mw",
           "energy_region_mj", "nvml_clock_event_reasons_union", "gpu_nvml_enforced_power_limit_mw")


def accepted(attempt_dir: Path) -> dict[tuple, dict]:
    """The valid attempt of each treatment, or its last attempt when none is valid."""
    chosen = {}
    for runs in sorted(attempt_dir.glob("artifacts/trials/*/stencil/runs.csv")):
        with runs.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        valid = [row for row in rows if row.get("valid") == "True"]
        row = (valid or rows)[-1]
        key = tuple(row[name] for name in KEYS)
        if key in chosen:
            raise SystemExit(f"Duplicate treatment {key} in {attempt_dir}")
        chosen[key] = row
    if not chosen:
        raise SystemExit(f"No runs.csv under {attempt_dir}/artifacts/trials")
    return chosen


def calibration(attempt_dir: Path) -> dict:
    history = json.loads((attempt_dir / "artifacts/clock-calibration.json").read_text())
    report = json.loads((attempt_dir / "report.json").read_text()).get("calibration", {})
    keep = ("regime", "power_limit_w", "default_power_limit_w", "ceiling_mhz", "limited_floor_mhz", "budget_rows",
            "memory_candidate_mhz")
    return {"report": report, **{key: history[key] for key in keep if key in history},
            "scout": history.get("scout", []),
            "attempts": [{key: attempt.get(key) for key in ("graphics_mhz", "memory_mhz", "status", "failed_phase",
                                                             "diagnostic", "power_capped_samples")}
                         for attempt in history.get("attempts", [])]}


def ratio(numerator: str, denominator: str) -> str:
    try:
        return f"{float(numerator) / float(denominator):.4f}"
    except (TypeError, ValueError, ZeroDivisionError):
        return ""


def main(fixed_dir: Path, budget_dir: Path, output: Path) -> None:
    fixed, budget = accepted(fixed_dir), accepted(budget_dir)
    if set(fixed) != set(budget):
        raise SystemExit("The two attempts cover different treatments")
    output.mkdir(parents=True, exist_ok=False)
    with (output / "treatments.csv").open("x", newline="") as stream:
        fields = [*KEYS, *(f"{regime}_{name}" for regime in ("fixed", "budget") for name in COLUMNS),
                  "budget_over_fixed_kernel_time", "budget_over_fixed_energy"]
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for key in sorted(fixed):
            row = dict(zip(KEYS, key))
            for regime, rows in (("fixed", fixed), ("budget", budget)):
                row.update({f"{regime}_{name}": rows[key].get(name, "") for name in COLUMNS})
            row["budget_over_fixed_kernel_time"] = ratio(budget[key]["kernel_time_per_sim_s"],
                                                         fixed[key]["kernel_time_per_sim_s"])
            row["budget_over_fixed_energy"] = ratio(budget[key]["energy_region_mj"], fixed[key]["energy_region_mj"])
            writer.writerow(row)
    summary = {"fixed": {"attempt": str(fixed_dir), **calibration(fixed_dir)},
               "budget": {"attempt": str(budget_dir), **calibration(budget_dir)}}
    (output / "calibration.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
