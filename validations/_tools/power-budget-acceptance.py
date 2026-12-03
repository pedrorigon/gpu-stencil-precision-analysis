#!/usr/bin/env python3
"""V12 · Check a power budget smoke attempt against the acceptance criteria registered before collection (DEC-081).

Usage: power-budget-acceptance.py ATTEMPT [--origin ATTEMPT] [--receipts-match yes|no]

ATTEMPT is a published session attempt of validations/power-budget-smoke (sessions/NNNN/attempt-NNNN). The criteria
are those of validations/power-budget-smoke/README.md:
1. the calibration records the power_budget regime, an enforced power limit equal to the board default and a lock
   verified on every anchor row, with the memory clock locked;
2. the ceiling comes from the rows that the software power cap alone did not limit in the unlocked scout;
3. all rows end ok and valid under the study rule, with no ReproHPC control violation;
4. no row has a thermal, hardware slowdown or power brake event, and a clock below the ceiling only appears while
   power-limited: the software power cap, or a peak draw of at least 98% of the enforced limit (amended on
   2026-12-03 after tupi2 job 842898, as the README records);
5. the receipts are identical in the local and PCAD copies (given by the caller from the attestation).
A session that reverified a registered lock has no scout: criterion 2 then reads --origin, the attempt that calibrated
the lock, whose run must be the registry's origin.
It prints one JSON verdict per criterion and exits 0 only when all of them pass.
"""
import argparse
import csv
import json
from pathlib import Path
import sys

SOFTWARE_POWER_CAP = 0x4
POWER_OR_THERMAL = 0xEC
VIOLATIONS = 0xE8


def check(attempt: Path, receipts_match: bool | None, origin: Path | None = None) -> dict:
    report = json.loads((attempt / "report.json").read_text())
    history = json.loads((attempt / "artifacts/clock-calibration.json").read_text())
    calibration = report.get("calibration") or {}
    scouted, origin_run = history, None
    if calibration.get("source") == "registered":
        registered = (calibration.get("registry") or {}).get("origin", {}).get("run_id")
        if origin is not None:
            origin_run = json.loads((origin / "report.json").read_text()).get("run_id")
            if origin_run == registered:
                scouted = json.loads((origin / "artifacts/clock-calibration.json").read_text())
    verdict = {}

    verified = [entry for entry in history.get("attempts", []) if entry.get("status") == "verified"]
    lock = verified[-1] if verified else {}
    enforced, default = history.get("power_limit_w"), history.get("default_power_limit_w")
    limit_ok = enforced is not None and default is not None and abs(float(enforced) - float(default)) < 0.5
    verdict["1_calibration"] = {
        "pass": calibration.get("regime") == "power_budget" and limit_ok and bool(lock)
        and sorted(lock.get("verified_rows", [])) == sorted(history.get("rows", [])) and lock.get("memory_mhz") is not None,
        "regime": calibration.get("regime"), "enforced_w": enforced, "default_w": default,
        "lock": [lock.get("graphics_mhz"), lock.get("memory_mhz")], "verified_rows": lock.get("verified_rows"),
        "anchor_rows": history.get("rows"), "power_capped_samples": lock.get("power_capped_samples")}

    scout = scouted.get("scout", [])
    expected = [row["row"] for row in scout
                if row.get("events") is None or row["events"] & POWER_OR_THERMAL != SOFTWARE_POWER_CAP]
    verdict["2_ceiling_rows"] = {"pass": bool(expected) and scouted.get("budget_rows") == expected,
                                 "budget_rows": scouted.get("budget_rows"), "expected": expected,
                                 "ceiling_mhz": scouted.get("ceiling_mhz"), "source": calibration.get("source"),
                                 "origin_run": origin_run if scouted is not history else None}

    rows, trials = [], report.get("trials", [])
    for runs in sorted(attempt.glob("artifacts/trials/*/stencil/runs.csv")):
        with runs.open(newline="") as stream:
            attempts = list(csv.DictReader(stream))
        rows.append(next((row for row in attempts if row.get("valid") == "True"), attempts[-1]))
    violations = [trial["trial_id"] for trial in trials if (trial.get("execution") or {}).get("control_violations")]
    statuses = sorted({trial.get("status") for trial in trials})
    verdict["3_rows"] = {"pass": report.get("state") == "completed" and len(rows) == len(trials) > 0
                         and all(row.get("status") == "ok" and row.get("valid") == "True" for row in rows)
                         and not violations,
                         "state": report.get("state"), "trials": len(trials), "trial_statuses": statuses,
                         "valid_rows": sum(row.get("valid") == "True" for row in rows), "control_violations": violations}

    graphics = lock.get("graphics_mhz")
    tolerance = 15
    bad_events, uncapped_dips = [], []
    for row in rows:
        events = int(float(row.get("nvml_clock_event_reasons_union") or 0))
        label = f"{row['application']}/{row['workload_id']}/{row['strategy_id']}"
        if events & VIOLATIONS:
            bad_events.append(label)
        low = float(row.get("nvml_sm_clock_min_mhz") or 0)
        peak, limit = float(row.get("nvml_power_max_mw") or 0), float(row.get("gpu_nvml_enforced_power_limit_mw") or 0)
        limited = bool(events & SOFTWARE_POWER_CAP) or bool(limit and peak >= 0.98 * limit)
        if graphics is not None and low < graphics - tolerance and not limited:
            uncapped_dips.append(label)
    capped = [f"{row['application']}/{row['workload_id']}/{row['strategy_id']}" for row in rows
              if int(float(row.get("nvml_clock_event_reasons_union") or 0)) & SOFTWARE_POWER_CAP]
    verdict["4_events"] = {"pass": not bad_events and not uncapped_dips, "thermal_or_slowdown": bad_events,
                           "below_ceiling_without_cap": uncapped_dips, "rows_with_power_cap": capped}
    verdict["5_receipts"] = {"pass": receipts_match, "note": "from the local and PCAD attestations"}
    return verdict


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("attempt", type=Path)
    parser.add_argument("--origin", type=Path, help="Attempt that calibrated a registered lock")
    parser.add_argument("--receipts-match", choices=("yes", "no"))
    args = parser.parse_args()
    match = None if args.receipts_match is None else args.receipts_match == "yes"
    verdict = check(args.attempt, match, args.origin)
    print(json.dumps(verdict, indent=2))
    return 0 if all(item["pass"] is True for item in verdict.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
