"""Extract every catalogued stencil metric from one verified ReproHPC trial."""

import csv
import json
import math
from pathlib import Path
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


def finite(text: str | None) -> float | None:
    try:
        value = float(text) if text else None
    except ValueError:
        return None
    return value if value is not None and math.isfinite(value) else None


def record(metric: str, value: float | None, status: str) -> dict:
    return {"metric": metric, "value": value, "status": status, "source": RUNS_CSV}


def performance(row: dict, metric: str, column: str) -> dict:
    value = finite(row.get(column))
    valid = row.get("valid", "").lower() == "true" and value is not None and value > 0
    return record(metric, value, "valid" if valid else "invalid")


def accuracy(row: dict, metric: str, column: str) -> dict:
    value = finite(row.get(column))
    return record(metric, value, "missing" if value is None else "valid")


def measurements(trial: Path) -> list[dict]:
    row = native_row(trial)
    return [*(performance(row, metric, column) for metric, column in PERFORMANCE_COLUMNS.items()),
            *(accuracy(row, metric, column) for metric, column in ACCURACY_COLUMNS.items())]


if __name__ == "__main__":
    print(json.dumps(measurements(Path(sys.argv[1])), allow_nan=False))
