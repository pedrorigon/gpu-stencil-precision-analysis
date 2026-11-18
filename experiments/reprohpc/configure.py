"""Render ReproHPC steps for a staged stencil checkout."""

import argparse
import base64
import hashlib
import json
from pathlib import Path


def options(parser, *, controller=False):
    parser.add_argument("--partition", required=True, choices=("tupi", "grace"))
    parser.add_argument("--source", required=not controller, default="~/gpu-stencil-precision-analysis",
                        help="Git repository on the compute node")
    parser.add_argument("--revision", required=not controller, default="HEAD", help="Consumer revision")
    if controller:
        parser.set_defaults(adapter=None)
    else:
        parser.add_argument("--adapter", required=True, help="Stencil workload adapter")
    parser.add_argument("--bundle", help="Optional Git bundle containing the revision")
    parser.add_argument("--image", required=not controller)
    parser.add_argument("--embedded-bundle", type=Path, help="Bundle to stage inside a small Slurm validation job")
    parser.add_argument("--archive")
    parser.add_argument("--archive-sha256")
    parser.add_argument("--node")
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--walltime-s", type=int, default=1200)
    parser.add_argument("--scratch", default="/scratch/$USER")
    parser.add_argument("--results", default="~/reprohpc-results")
    parser.add_argument("--governor", help="Explicit opt-in to the requested PCAD governor")
    parser.add_argument("--gpu-clock", type=int, help="Require a preselected graphics clock in native batches")
    parser.add_argument("--numa", type=int, help="Optional process memory binding to one node")
    parser.add_argument("--design", help="Path to a pinned native stencil design")
    parser.add_argument("--platform", default=None if controller else "experiments/platforms/default.json")


def render(args, *, adapter_source=None, native_batches=None, native_sha256=None):
    preparation = []
    adapter = args.adapter
    bundle_hash = None
    bundle_path = args.bundle
    if args.embedded_bundle or adapter_source is not None:
        if args.bundle and args.embedded_bundle:
            raise ValueError("Choose either a shared --bundle or --embedded-bundle")
        if adapter_source is None:
            adapter_source = Path(args.adapter).read_bytes()
        bundle = args.embedded_bundle.read_bytes() if args.embedded_bundle else b""
        if len(bundle) > 1_000_000:
            raise ValueError("Stage a bundle larger than one megabyte on a compute node")
        bundle_hash = hashlib.sha256(bundle).hexdigest() if bundle else None
        stage_code = (
            "from pathlib import Path; from base64 import b64decode; import sys; "
            "root=Path(sys.argv[1]); (root/'stencil.bundle').write_bytes(b64decode(''.join(sys.argv[3:]))); "
            "(root/'stencil_workload.py').write_bytes(b64decode(sys.argv[2]))"
        )
        encoded = base64.b64encode(bundle).decode()
        chunks = [encoded[index:index + 60000] for index in range(0, len(encoded), 60000)]
        preparation.append(["python3", "-c", stage_code, "{workspace}", base64.b64encode(adapter_source).decode(),
                            *chunks])
        adapter = "{workspace}/stencil_workload.py"
        if bundle:
            bundle_path = "{workspace}/stencil.bundle"
    setup = ["python3", adapter, "prepare", "--source", args.source, "--revision", args.revision, "--image", args.image]
    for arg in ("bundle", "archive", "archive_sha256"):
        if value := (bundle_path if arg == "bundle" else getattr(args, arg)):
            setup.extend(["--" + arg.replace("_", "-"), value])
    if args.design:
        setup.extend(["--design", args.design])
    if native_sha256:
        setup.extend(["--design-sha256", native_sha256])
    preparation.append(setup)
    controls = {"affinity": "auto", "exclusive_gpu": True}
    mutations = []
    if args.governor:
        mutations.append("governor")
        controls["governor"] = args.governor
    if args.gpu_clock:
        mutations.append("gpu_clock_mhz")
        controls["gpu_clock_mhz"] = {"value": args.gpu_clock, "baseline": "default", "required": bool(native_batches)}
    if args.numa is not None:
        controls["numa_nodes"] = {"value": [args.numa], "required": False}
    arm = args.partition == "grace"
    command = ["python3", adapter, "measure", "--platform", args.platform]
    design = {"order": "ordered"}
    if native_batches:
        ranges = ",".join(batch.selector for batch in native_batches)
        command += ["--batch", "{block}", "--ranges", ranges]
        if args.gpu_clock:
            command += ["--require-sm-clock", str(args.gpu_clock)]
        design.update(replicates=len(native_batches), stop_on_invalid_block=True)
    elif not args.design:
        command += ["{application}", "{precision}"]
        design = {"factors": {"application": ["fletcher", "hotspot3d"], "precision": ["fp32", "fp64"]},
                  "replicates": 2, "seed": 20261117, "order": "shuffle"}
    manifest = [{"replicate": batch.replicate, "run_order": batch.selector} for batch in native_batches or ()]
    config = {
        "schema": 1, "name": f"stencil-{args.partition}",
        "profile": {"name": f"pcad-{args.partition}", "scheduler": "slurm", "partition": args.partition,
                    "backend": "pcad", "allow_mutation": mutations},
        "resources": {"walltime_s": args.walltime_s, "flush_margin_s": 60, "exclusive": True, "cpus": 2,
                      "gpus": 1, "gpu_model": "L40S" if arm else "RTX 4090", "architecture": "aarch64" if arm else "x86_64",
                      "qos": "short", "hosts": [args.node] if args.node else [], "exclude": args.exclude},
        "workload": {
            "cwd": "~", "prepare": preparation, "prepare_timeout_s": args.walltime_s - 180, "timeout_s": args.walltime_s - 180 if args.design else 120,
            "command": command,
            "artifacts": ["stencil/runs.csv", "stencil/campaign.json", "stencil/MANIFEST.sha256"],
            "software": {"stencil_source": args.revision, "container": args.image, "cuda": "12.9",
                         **({"bundle_sha256": bundle_hash} if bundle_hash else {})},
        },
        "design": design,
        "monitor_interval_s": 0.5, "controls": controls, "results_dir": args.results, "scratch_dir": args.scratch,
        "metadata": {"measurement_use": "reprohpc_native" if native_batches else
                     "native_design" if args.design else "migration_validation_only",
                     "primary_metric": "native CUDA kernel timing", "native_batches": manifest},
    }
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options(parser)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = render(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.output.write_text(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    main()
