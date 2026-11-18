"""Verify and summarize one completed ReproHPC stencil validation session."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from io import TextIOWrapper
import json
import math
from pathlib import Path
from statistics import median
import tarfile

from reprohpc.config import require
from reprohpc.io import ReproError, verify_session


def summarize(directory: Path) -> dict:
    receipt = verify_session(directory)
    report = receipt["report"]
    groups = defaultdict(list)
    with tarfile.open(directory / receipt["archive"]) as archive:
        controls = json.load(archive.extractfile("controls.json"))["controls"]
        for trial in report["trials"]:
            if trial["status"] != "ok":
                continue
            name = f"trials/{trial['trial_id']}/stencil/runs.csv"
            metadata = trial["artifacts"].get("stencil/runs.csv")
            require(metadata and sha256(archive.extractfile(name).read()).hexdigest() == metadata["sha256"],
                    f"Native CSV checksum differs for {trial['trial_id']}")
            with TextIOWrapper(archive.extractfile(name), encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))
            require(len(rows) == 1, f"Unexpected native row count for {trial['trial_id']}")
            row = rows[0]
            require(row["status"] == "ok" and row["valid"].lower() == "true", "Invalid native stencil row")
            factors = trial["factors"]
            require(all(row[key] == factors[key] for key in ("application", "precision")),
                    f"Native treatment differs for {trial['trial_id']}")
            seconds = float(row["kernel_time_per_sim_s"])
            require(math.isfinite(seconds) and seconds > 0, "Invalid native CUDA kernel time")
            groups[row["application"], row["precision"]].append({
                "block": trial["block"], "seconds": seconds, "native_state_sha256": row.get("final_state_sha256"),
            })
    grouped = []
    for (application, precision), rows in sorted(groups.items()):
        values = [row["seconds"] for row in rows]
        middle = median(values)
        digests = [row["native_state_sha256"] for row in rows]
        grouped.append({"application": application, "precision": precision, "trials": rows,
                        "median_kernel_time_s": middle,
                        "relative_range": (max(values) - min(values)) / middle if len(values) > 1 else None,
                        "identical_state_hashes": len(set(digests)) == 1 if len(rows) > 1 and all(digests) else None})
    return {
        "state": report["state"], "allocation": report["allocation"], "complete_blocks": report["completed_blocks"],
        "attempted_trials": len(report["trials"]), "valid_trials": sum(len(group) for group in groups.values()),
        "archive_sha256": receipt["sha256"], "framework": report["framework"], "controls": controls,
        "treatments": grouped, "inference_scope": "descriptive within one allocation",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    args = parser.parse_args()
    try:
        result = summarize(args.session)
    except (ReproError, ValueError, OSError, KeyError, tarfile.TarError) as error:
        parser.exit(2, f"validation summary: {error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(result["state"] != "completed")


if __name__ == "__main__":
    raise SystemExit(main())
