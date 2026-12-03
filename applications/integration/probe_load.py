"""Execute one representative stencil load for the framework's GPU clock probe."""

import argparse
from pathlib import Path
import subprocess

import common as C


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", required=True)
    parser.add_argument("--row", required=True, type=int)
    parser.add_argument("--build-dir", required=True)
    parser.add_argument("--host-memory", choices=("pinned", "pageable"), required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--seconds", required=True, type=int)
    parser.add_argument("--soak", required=True, type=int)
    parser.add_argument("--block-policy", choices=C.BLOCK_POLICIES, default="original")
    args = parser.parse_args()
    rows = C.read_csv(args.design)
    if not 1 <= args.row <= len(rows) or args.seconds < 1 or args.soak < 0:
        parser.error("Invalid probe index or duration")
    row = rows[args.row - 1]
    workload = C.load_workloads(C.workload_catalogs())[row["workload_id"]]
    # The probe runs the treatment's own block shape (DEC-083), so calibration loads what the trials will run.
    workload, _ = C.shaped_workload(workload, row, args.block_policy,
                                    C.gpu_name(C.device_uuid("0")) if args.block_policy == "tuned" else None)
    Path(args.output).mkdir(parents=True, exist_ok=True)
    command = C.command(args.build_dir, workload, row["precision"], args.output, "clock-probe", 0,
                        host_memory=args.host_memory, extra=("--no-save-final", "--min-region-s", args.seconds + args.soak,
                                                             "--max-repetitions", 10000000,
                                                             "--rounding-seed", row["rounding_seed"]))
    return subprocess.run(command, env=C.run_env()).returncode


if __name__ == "__main__":
    raise SystemExit(main())
