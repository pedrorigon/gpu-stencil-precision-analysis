"""Extract every catalogued stencil metric from one verified ReproHPC trial."""

import csv
import json
import math
from pathlib import Path
import re
import sys

RUNS_CSV = "stencil/runs.csv"
PERFORMANCE_COLUMNS = {"kernel_time_per_sim_s": "kernel_time_per_sim_s", "time_total_s": "time_total_s",
                       "energy_region_mj": "energy_region_mj"}
ACCURACY_COLUMNS = {"relative_l2_error": "acc_relative_l2_error", "max_abs_error": "acc_max_abs_error",
                    "max_abs_error_rel_running_plane_max_interior": "acc_max_abs_error_rel_running_plane_max_interior"}


def native_row(trial: Path) -> dict:
    """The design row's first valid attempt, or its last attempt when none is valid (docs/09, section 4)."""
    with (trial / RUNS_CSV).open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    orders = {row.get("run_order") for row in rows}
    if not rows or len(orders) != 1:
        raise ValueError(f"Expected the attempts of one native row, received {len(rows)} attempts of {len(orders)} rows")
    return next((row for row in rows if row.get("valid", "").lower() == "true"), rows[-1])


# Native outcomes that are results, not failures (docs/09 §4), and the reason the metric then has no value.
OUTCOME_REASONS = {"resource_unavailable": "unsupported", "domain_unsupported": "not_applicable"}
# Validity reasons of the measurement protocol (docs/09 §3); a failed run ("status") has no measurement to violate it.
PROTOCOL_REASONS = {"contaminated", "concurrency_unknown", "no_samples", "sm_clock", "mem_clock", "power_limit",
                    "region_short"}


def number(text: str | None) -> float | None:
    try:
        return float(text) if text else None
    except ValueError:
        return None


def finite(text: str | None) -> float | None:
    value = number(text)
    return value if value is not None and math.isfinite(value) else None


def truthy(text: str | None) -> bool:
    return (text or "").strip().lower() in ("true", "1")


def record(metric: str, value: float | None, status: str, reason: str | None = None) -> dict:
    return {"metric": metric, "value": value, "status": status, "source": RUNS_CSV, **({"reason": reason} if reason else {})}


def performance(row: dict, metric: str, column: str) -> dict:
    if reason := OUTCOME_REASONS.get(row.get("status", "")):
        return record(metric, None, "missing", reason)
    raw, value = row.get(column), finite(row.get(column))
    if not truthy(row.get("valid")):
        reasons = set(re.split(r"[;,| ]+", row.get("invalid_reasons") or "")) & PROTOCOL_REASONS
        return record(metric, value, "invalid", "protocol_violation" if reasons else None)
    if value is None:
        return record(metric, None, "invalid", "non_finite") if number(raw) is not None else record(metric, None, "missing")
    return record(metric, value, "valid" if value > 0 else "invalid")


def accuracy(row: dict, metric: str, column: str) -> dict:
    raw, value = row.get(column), finite(row.get(column))
    if value is not None:
        return record(metric, value, "valid")
    if number(raw) is not None:
        return record(metric, None, "invalid", "non_finite")
    designed = row.get("accuracy")
    return record(metric, None, "missing", "not_measured" if designed is not None and not truthy(designed) else None)


def measurements(trial: Path) -> list[dict]:
    row = native_row(trial)
    return [*(performance(row, metric, column) for metric, column in PERFORMANCE_COLUMNS.items()),
            *(accuracy(row, metric, column) for metric, column in ACCURACY_COLUMNS.items())]


if __name__ == "__main__":
    print(json.dumps(measurements(Path(sys.argv[1])), allow_nan=False))
