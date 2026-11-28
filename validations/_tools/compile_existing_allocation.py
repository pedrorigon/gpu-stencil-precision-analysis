"""Freeze a registered validation for an existing allocation with an explicit walltime budget (DEC-080).

The budget replaces only the session walltime (and, for rows that publish fields, the publication caps). The plan,
workload, controls, metadata and runtime must stay identical to the regular compilation.
"""
import argparse
import json
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("worker", help="ReproHPC worker zipapp")
parser.add_argument("directory", help="Validation directory, for example validations/precision-e1a-fields")
parser.add_argument("profile", help="Deployment profile")
parser.add_argument("revision", help="Frozen study revision")
parser.add_argument("budget", type=int, help="Walltime budget in seconds inside the allocation")
parser.add_argument("--target", default="tupi")
parser.add_argument("--node", default=socket.gethostname().split(".")[0])
parser.add_argument("--publication-caps", action="store_true", help="Allow field-heavy rows to publish within the budget")
args = parser.parse_args()
sys.path.insert(0, args.worker)

from reprohpc.config import Experiment  # noqa: E402
from reprohpc.deployment import Deployment  # noqa: E402
from reprohpc.design import make_plan  # noqa: E402
from reprohpc.io import digest  # noqa: E402
from reprohpc.specs import compile_run, load_specification  # noqa: E402

source = load_specification(Path(args.directory))
assert source.directory.parent == source.root / "validations", "Only validations run with an existing-allocation budget"
assert source.document["protocol"]["status"] == "registered", "The validation protocol must be registered"
assert source.document["protocol"]["measurement_use"] == "exploratory", "Validations are exploratory"
assert 600 <= args.budget <= 14400, "Budget outside 600-14400 s"
with TemporaryDirectory(prefix="validation-compile-") as staging:
    spec = Deployment.load(Path(args.profile)).apply(source)
    compiled = compile_run(spec, args.target, args.revision, Path(staging), node=args.node)
    initial = compiled.as_dict()
    data = {**initial, "resources": {**initial["resources"], "walltime_s": args.budget}}
    if args.publication_caps:
        data["publication"] = {**initial["publication"], "max_publish_s": 3000, "max_unpublished_s": 5400}
    frozen = Experiment.parse(data)
    assert digest(make_plan(frozen.design)) == digest(make_plan(compiled.design))
    assert frozen.workload == compiled.workload and frozen.controls == compiled.controls
    assert frozen.metadata == compiled.metadata and frozen.runtime == compiled.runtime
    print(json.dumps(frozen.as_dict(), ensure_ascii=False, indent=2))
