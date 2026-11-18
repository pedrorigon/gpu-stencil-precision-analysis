"""Extract declared numerical observations from one frozen stencil trial."""

import csv
import json
import math
from pathlib import Path
import sys


RUNS_CSV = "stencil/runs.csv"
KERNEL_METRIC = "kernel_time_per_sim_s"


def measurement(path: Path) -> dict:
    with (path / RUNS_CSV).open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 1:
        raise ValueError(f"Expected one native row, received {len(rows)}")
    row = rows[0]
    parsed = float(row[KERNEL_METRIC]) if row.get(KERNEL_METRIC) else None
    value = parsed if parsed is not None and math.isfinite(parsed) else None
    valid = row["valid"].lower() == "true" and value is not None and value > 0
    return {"metric": KERNEL_METRIC, "value": value, "status": "valid" if valid else "invalid", "source": RUNS_CSV}


if __name__ == "__main__":
    print(json.dumps([measurement(Path(sys.argv[1]))], allow_nan=False))
