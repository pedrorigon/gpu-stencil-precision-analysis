"""Freeze a registered experiment for sessions inside an existing allocation, with an explicit session budget.

The counterpart of validations/_tools/compile_existing_allocation.py for scientific experiments (Etapa 3, DEC-102). The
budget replaces only the session walltime; the plan, workload, controls, metadata and runtime stay identical to the
regular compilation. One compiled file serves every session of the execution, so a resumed session sees the same
configuration.
"""
import argparse
import json
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("worker", help="ReproHPC worker zipapp")
parser.add_argument("directory", help="Experiment directory, for example experiments/precision-strategies-e3")
parser.add_argument("profile", help="Deployment profile")
parser.add_argument("revision", help="Registered study revision")
parser.add_argument("budget", type=int, help="Walltime budget of each session in seconds")
parser.add_argument("--target", default="tupi")
parser.add_argument("--node", default=socket.gethostname().split(".")[0])
parser.add_argument("--rehearsal", action="store_true", help="Rehearse the pipeline, publishing only to rehearsal-raw")
args = parser.parse_args()
sys.path.insert(0, args.worker)

from reprohpc.config import Experiment  # noqa: E402
from reprohpc.deployment import Deployment  # noqa: E402
from reprohpc.design import make_plan  # noqa: E402
from reprohpc.io import digest  # noqa: E402
from reprohpc.specs import compile_run, load_specification  # noqa: E402

source = load_specification(Path(args.directory))
assert source.directory.parent == source.root / "experiments", "Only experiments run with this compiler"
protocol = source.document["protocol"]
assert protocol["status"] == "registered" and protocol["measurement_use"] == "scientific", "Register the experiment first"
assert 600 <= args.budget <= 86400, "Budget outside 600-86400 s"
with TemporaryDirectory(prefix="experiment-compile-") as staging:
    spec = Deployment.load(Path(args.profile)).apply(source)
    compiled = compile_run(spec, args.target, args.revision, Path(staging), node=args.node)
    initial = compiled.as_dict()
    data = {**initial, "resources": {**initial["resources"], "walltime_s": args.budget}}
    if args.rehearsal:
        assert Path(initial["results_dir"]).name == "rehearsal-raw", "A rehearsal publishes to rehearsal-raw"
    frozen = Experiment.parse(data)
    assert digest(make_plan(frozen.design)) == digest(make_plan(compiled.design))
    assert frozen.workload == compiled.workload and frozen.controls == compiled.controls
    assert frozen.metadata == compiled.metadata and frozen.runtime == compiled.runtime
    print(json.dumps(frozen.as_dict(), ensure_ascii=False, indent=2))
