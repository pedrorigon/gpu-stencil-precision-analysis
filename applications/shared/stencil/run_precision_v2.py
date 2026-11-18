#!/usr/bin/env python3
"""DEC-034: serial validation / randomized complete-block pilot, preserving every run.

Collection only. Statistical summaries and figures belong to analysis/precision_v2.py.
No clock, power, system service, git, or remote-node settings are modified.
"""
import argparse
import csv
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C


def snapshot():
    roots = ("src", "cmake", "tests", "applications/shared/stencil")
    paths = [Path(C.ROOT) / "CMakeLists.txt", Path(C.ROOT) / "flake.lock"]
    for root in roots:
        paths += [p for p in (Path(C.ROOT) / root).rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc",)]
    return {str(p.relative_to(C.ROOT)): C.sha256(str(p)) for p in sorted(set(paths))}


def workload(app, size, steps,absorb=8):
    common = {"application": app, "workload_id": f"v2-{app}-{size}-{steps}",
              "nx": str(size), "ny": str(size), "nz": str(size), "steps": str(steps)}
    if app == "hotspot3d":
        common.update(input="synthetic", seed="1")
    else:
        common.update(absorb=str(absorb), dx="12.5", dy="12.5", dz="12.5", dt="0.001",
                      tmax=format(steps * .001, ".9g"), block_x="32", block_y="8")
    return common


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--output", required=True, help="new campaign directory; never overwritten")
    ap.add_argument("--application", choices=tuple(C.PRECISIONS), required=True)
    ap.add_argument("--precisions", required=True)
    ap.add_argument("--sizes", default="32")
    ap.add_argument("--steps", type=int, default=500)
    ap.add_argument("--absorb",type=int,default=8,help="Fletcher absorbing layers per face")
    ap.add_argument("--no-diagnostics",action="store_true",help="validation snapshots without conversion-counter overhead")
    ap.add_argument("--replicates", type=int, default=1)
    ap.add_argument("--phase", choices=("validate", "benchmark"), default="validate")
    ap.add_argument("--graphs", choices=("off", "on", "both"), default="off")
    ap.add_argument("--every", type=int, default=10)
    ap.add_argument("--stride", type=int, default=2)
    ap.add_argument("--design-seed", type=int, default=20261109)
    ap.add_argument("--device", default="0")
    ap.add_argument("--warmup-ms", type=float, default=200)
    ap.add_argument("--timeout-s", type=float, default=600)
    args = ap.parse_args()
    sizes = [int(v) for v in args.sizes.split(",")]
    precisions = args.precisions.split(",")
    if any(p not in C.ALL_PRECISIONS[args.application] for p in precisions):
        ap.error("unknown precision; see common.ALL_PRECISIONS")
    if min(sizes) < 2 or args.steps < 0 or args.replicates < 1 or args.every < 1 or args.stride < 1 or args.absorb<0:
        ap.error("invalid dimensions, steps, replicate count, or sampling")
    graphs = (False, True) if args.graphs == "both" else (args.graphs == "on",)
    build, out = os.path.abspath(args.build_dir), Path(args.output).resolve()
    for p in set(precisions + ["fp64"]):
        if not os.path.isfile(C.executable(build, args.application, p)):
            ap.error("binary missing: " + C.executable(build, args.application, p))
    out.mkdir(parents=True, exist_ok=False)
    source_hashes = snapshot()
    C.write_json(str(out / "source_hashes.json"), source_hashes)
    with tarfile.open(out/"sources.tar.gz","w:gz") as tar:
        for rel in source_hashes:tar.add(Path(C.ROOT)/rel,arcname=rel)
    frozen=out/"binaries"
    for p in set(precisions+["fp64"]):
        exe=Path(C.executable(build,args.application,p));dest=frozen/exe.relative_to(build)
        if not dest.exists():dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(exe,dest)
    rng = random.Random(args.design_seed)
    design = []
    for rep in range(1, args.replicates + 1):
        # Separate rounding replicates; graph pairs use common random numbers.
        seed = int.from_bytes(hashlib.sha256(f"{args.design_seed}:{rep}".encode()).digest()[:8], "little")
        block = [dict(precision=p, size=n, graph=g, replicate=rep, rounding_seed=seed)
                 for p, n, g in itertools.product(precisions, sizes, graphs)]
        rng.shuffle(block)
        design.extend(block)
    for i, row in enumerate(design, 1):
        row.update(run_order=i, application=args.application, steps=args.steps, phase=args.phase)
    with open(out / "design.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(design[0])); w.writeheader(); w.writerows(design)
    C.write_json(str(out / "campaign.json"), {
        "schema": "precision_v2_campaign/1", "application": args.application, "phase": args.phase,
        "created_utc": C.utcnow(), "argv": sys.argv, "git": C.git_state(), "build_git": C.build_git_info(build),
        "environment": C.environment_identity(), "device_uuid": C.device_uuid(args.device),
        "design_seed": args.design_seed, "randomization": "complete blocks by replicate",
        "input_seed": 1, "rounding_seed_independent_of_input": True,
        "frozen_binaries":"binaries/", "source_archive":"sources.tar.gz",
        "reference": "fp64", "timings_from_validation_are_not_performance_evidence": True,
        "diagnostics":args.phase=="validate" and not args.no_diagnostics,
        "references": {str(n): workload(args.application, n, args.steps,args.absorb) for n in sizes}})
    C.collect_environment(str(out / "environment"), build)
    env = C.run_env()
    fields = ["run_order", "application", "precision", "size", "steps", "replicate", "rounding_seed", "graph", "phase",
              "status", "exit_code", "run_dir", "binary_sha256", "final_state_sha256", "runner_wall_s", "contaminated"]

    def execute(w, precision, directory, run_id, mode, rounding_seed=0, graph=False, frames=False):
        busy=C.compute_apps(C.device_uuid(args.device))
        if busy:raise RuntimeError(f"GPU occupied before {run_id}: {busy}; campaign preserved for inspection")
        extra = ["--rounding-seed", rounding_seed]
        if mode == "validate":
            if not args.no_diagnostics:extra += ["--diagnostics"]
            if args.application == "fletcher": extra += ["--save-q"]
            if frames: extra += ["--state-every", args.every, "--state-stride", args.stride]
        if graph: extra += ["--cuda-graph"]
        cmd = C.command(str(frozen), w, precision, str(directory), run_id, args.device, mode=mode, nvml_ms=20,
                        warmup_ms=args.warmup_ms if mode == "benchmark" else 0, extra=extra)
        rec = C.run_process(cmd, str(directory), args.timeout_s, env)
        C.write_json(str(directory / "run.json"), rec)
        return rec

    for n in sizes:
        d = out / "references" / str(n)
        rec = execute(workload(args.application, n, args.steps,args.absorb), "fp64", d, f"reference-{n}", "validate",
                      frames=args.phase == "validate")
        if rec["exit_code"] != 0: raise RuntimeError(f"FP64 reference failed; inspect {d}")
    with open(out / "runs.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader()
        for row in design:
            d = out / "runs" / f"{row['run_order']:05d}_{row['precision']}_{row['size']}_r{row['replicate']}_g{int(row['graph'])}"
            rec = execute(workload(args.application, row["size"], args.steps,args.absorb), row["precision"], d, d.name,
                          args.phase, row["rounding_seed"], row["graph"], args.phase == "validate" and not row["graph"])
            status = "ok" if rec["exit_code"] == 0 else "resource_unavailable" if rec["exit_code"] == 5 else "failed"
            stored = dict(row, status=status, exit_code=rec["exit_code"], run_dir=str(d.relative_to(out)),
                          binary_sha256=C.sha256(C.executable(str(frozen), args.application, row["precision"])),
                          runner_wall_s=rec["runner_wall_s"], final_state_sha256="",contaminated="unknown")
            if status == "ok":
                result = C.load_json(str(d / "result.json"))
                if result["config"]["numerical_contract"]["version"] != 2: raise RuntimeError("stale binary: contract v2 required")
                stored["final_state_sha256"] = C.sha256(str(d / "final_state.bin"))
                procs=result.get("nvml",{}).get("compute_procs_max_in_region")
                if procs is not None and procs>=0:stored["contaminated"]=procs>1
            writer.writerow(stored); f.flush()
            print(f"{row['run_order']}/{len(design)} {d.name}: {status}", flush=True)
    C.collect_environment(str(out / "environment_end"), build)
    C.write_json(str(out / "source_hashes_end.json"), snapshot())
    with open(out / "MANIFEST.sha256", "w") as f:
        for p in sorted(out.rglob("*")):
            if p.is_file() and p.name != "MANIFEST.sha256": f.write(f"{C.sha256(str(p))}  {p.relative_to(out)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
