"""Render the stencil study's pinned ReproHPC configuration."""

import argparse
from base64 import b64encode
import hashlib
import json
import os
from pathlib import Path
import subprocess

from batch_plan import batches
from reprohpc.config import apply_target
from reprohpc.io import ReproError

ROOT = Path(__file__).resolve().parents[2]
STUDY = "experiments/stencil-precision/study.json"
ADAPTER = "experiments/stencil-precision/stencil_workload.py"


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, stdout=subprocess.PIPE).stdout


def show(revision: str, path: str) -> bytes:
    return git("show", f"{revision}:{path}")


def render(args) -> dict:
    revision = git("rev-parse", "--verify", "--end-of-options", f"{args.revision}^{{commit}}").decode().strip()
    study = json.loads(show(revision, STUDY))
    selection = study["campaigns"][args.set]
    target = study["targets"][args.partition]
    config = {"schema": 1, "name": f"stencil-{args.partition}",
              "resources": {**study["resources"], "walltime_s": args.walltime_s,
                            "hosts": [args.node] if args.node else [], "exclude": args.exclude},
              "controls": study["controls"], "monitor_interval_s": study["monitor_interval_s"]}
    if "site_target" in target:
        profiles = os.environ.get("REPROHPC_PROFILES")
        if not profiles:
            raise ValueError("Use the Nix controller shell to load the pinned ReproHPC site targets")
        config["resources"]["gpu_model"] = target["gpu_model"]
        apply_target(config, Path(profiles) / target["site_target"])
    else:
        config["profile"] = target["profile"]
        config["resources"].update(target["resources"])
    platform = args.platform or target["platform"]
    site = json.loads(show(revision, target["platform"]))["site"]
    if selection.get("require_node") and not args.node:
        raise ValueError("Specify --node to keep the native blocks on the same host")
    migration_smoke = "treatments" in selection
    if migration_smoke and (args.design or args.batch_rows is not None):
        raise ValueError("The preregistered migration smoke uses its own fixed design")

    image = args.image or site["container"].removeprefix("podman:")
    archive = site["image_archive"]
    if isinstance(archive, dict):
        archive = archive[config["resources"]["architecture"]]
    scratch = site["scratch"]
    if isinstance(scratch, dict):
        scratch = scratch.get(args.node, scratch["default"])
    minimum = args.min_scratch_gib
    if minimum is None and not migration_smoke:
        minimum = site.get("min_free_gib")
    if minimum is not None:
        config["resources"]["min_scratch_gib"] = minimum

    adapter = "{workspace}/stencil_workload.py"
    source = show(revision, ADAPTER)
    staged = {"stencil_workload.py": b64encode(source).decode()}
    software = {"stencil_source": revision, "container": image, "cuda": study["cuda"]}
    bundle_path = args.bundle
    if args.embedded_bundle:
        if args.embedded_bundle.stat().st_size > 1_000_000:
            raise ValueError("Bundles larger than 1 MB must use a node-accessible --bundle path")
        bundle = args.embedded_bundle.read_bytes()
        if not bundle:
            raise ValueError("The embedded Git bundle is empty")
        staged["stencil.bundle"] = b64encode(bundle).decode()
        bundle_path = "{workspace}/stencil.bundle"
        software["bundle_sha256"] = hashlib.sha256(bundle).hexdigest()
    prepare = ["python3", adapter, "prepare", "--source", args.source, "--revision", revision, "--image", image,
               "--archive", args.archive or archive]
    if bundle_path:
        prepare += ["--bundle", bundle_path]
    if args.archive_sha256:
        prepare += ["--archive-sha256", args.archive_sha256]
    metadata = {**config.get("metadata", {}), "primary_metric": "native CUDA kernel timing", "native_batches": []}
    if migration_smoke:
        design = selection["treatments"]
        command = ["python3", adapter, "measure", "--platform", args.platform or selection["platform"],
                   "{application}", "{precision}"]
        metadata["measurement_use"] = "migration_validation_only"
    else:
        path = args.design or selection["design"]
        if args.design and Path(args.design).parent == Path("experiments/design"):
            frozen = {Path(value["design"]).name: value["design"]
                      for value in study["campaigns"].values() if "design" in value}
            path = frozen.get(Path(args.design).name, args.design)
        design_source = show(revision, path)
        design_metadata = json.loads(show(revision, str(Path(path).with_suffix(".meta.json"))))
        digest = hashlib.sha256(design_source).hexdigest()
        if design_metadata.get("output_sha256") and design_metadata["output_sha256"] != digest:
            raise ValueError("The pinned design's checksum differs from its metadata")
        plan = batches(design_source.decode(), design_metadata, args.batch_rows)
        design = {"order": "ordered", "replicates": len(plan), "stop_on_invalid_block": True}
        command = ["python3", adapter, "measure", "--platform", platform, "--batch", "{block}",
                   "--ranges", ",".join(batch.selector for batch in plan)]
        prepare += ["--design", path, "--design-sha256", digest]
        metadata.update(measurement_use="reprohpc_native",
                        native_batches=[{"replicate": batch.replicate, "run_order": batch.selector} for batch in plan])

    configured_time = args.walltime_s - 180
    return {
        **config,
        "workload": {"cwd": "~", "prepare": [prepare], "prepare_timeout_s": configured_time,
                     "timeout_s": 120 if migration_smoke else configured_time, "command": command,
                     "staged_files": staged, "software": software,
                     "artifacts": ["stencil/runs.csv", "stencil/campaign.json", "stencil/MANIFEST.sha256"]},
        "design": design, "results_dir": args.results or config.get("results_dir", "~/reprohpc-results"),
        "scratch_dir": args.scratch or scratch, "metadata": metadata,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    study = json.loads((ROOT / STUDY).read_text())
    parser.add_argument("--set", default="smoke", choices=study["campaigns"])
    parser.add_argument("--partition", required=True, choices=study["targets"])
    parser.add_argument("--node")
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--source", default="~/gpu-stencil-precision-analysis", help="Git checkout on the compute node")
    parser.add_argument("--revision", default="HEAD", help="Git revision for the study, workload and design")
    bundles = parser.add_mutually_exclusive_group()
    bundles.add_argument("--bundle", help="Git bundle accessible from the compute node")
    bundles.add_argument("--embedded-bundle", type=Path, help="Small Git bundle to stage inside the job")
    parser.add_argument("--image")
    parser.add_argument("--archive")
    parser.add_argument("--archive-sha256")
    parser.add_argument("--walltime-s", type=int, default=1200)
    parser.add_argument("--scratch")
    parser.add_argument("--min-scratch-gib", type=int)
    parser.add_argument("--results")
    parser.add_argument("--design", help="Path to a pinned native stencil design")
    parser.add_argument("--platform", help="Path to the native measurement profile in the pinned checkout")
    parser.add_argument("--batch-rows", type=int, help="Split each native replicate into consecutive ranges")
    try:
        print(json.dumps(render(parser.parse_args())))
    except (ReproError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
