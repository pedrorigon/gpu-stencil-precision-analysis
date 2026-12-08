"""Join verified native stencil tables to the complete frozen ReproHPC designs."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import csv
from functools import lru_cache
from hashlib import sha256 as hash_bytes
from io import TextIOWrapper
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from reprohpc.api import ReproError, open_session, published_attempts, require, sha256, verify_session, write_json
from reprohpc.io import SESSION_SCHEMA, digest
from reprohpc.outcomes import SETTLED_TRIALS
from reprohpc.results import session_lock
from reprohpc.storage import publication_inventory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "applications/integration"))
from dispatch import plan_treatments  # noqa: E402
from numerical.probe_tables import append_probe_tables  # noqa: E402


@dataclass
class Execution:
    path: Path
    inventory: list
    receipts: list
    experiment: dict
    provenance: dict
    report: dict
    plan: list

    @property
    def node(self):
        return self.path.parent.name


def csv_rows(archive, name):
    with TextIOWrapper(archive.extractfile(name), encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def json_member(archive, name):
    with archive.extractfile(name) as stream:
        return json.load(stream)


def member_sha(archive, name):
    with archive.extractfile(name) as stream:
        return hash_bytes(stream.read()).hexdigest()


def adapter_options(spec):
    """The adapter arguments that shape the prepared native rows, from the frozen workload command: CUDA Graphs on every
    row (--cuda-graph) and the accuracy policy (--accuracy-policy), the Etapa 3 constants (DEC-102). Executions frozen
    before them carry neither and keep the defaults."""
    command = list(spec.get("workload", {}).get("command", []))
    policy = "first-block-and-sr"
    for index, item in enumerate(command):
        if item.startswith("--accuracy-policy="):
            policy = item.split("=", 1)[1]
        elif item == "--accuracy-policy" and index + 1 < len(command):
            policy = command[index + 1]
    return SimpleNamespace(cuda_graph="--cuda-graph" in command, accuracy_policy=policy)


def verify_execution(run, include_validation=False):
    run = run.resolve()
    require(run.is_dir(), f"Execution directory does not exist: {run}")
    receipts = [(path, verify_session(path)) for path in published_attempts(run)]
    inventory = publication_inventory(run, receipts)
    require(all(receipt["schema"] == SESSION_SCHEMA for _, receipt in receipts), "Expected structured ReproHPC receipts")
    if not receipts:
        return Execution(run, inventory, [], {}, {}, {}, [])
    path, receipt = receipts[0]
    report = receipt["report"]
    for other, candidate in receipts:
        require(all(candidate["report"].get(key) == report[key] for key in
                    ("run_id", "config_sha256", "plan_sha256", "plan_csv_sha256")),
                f"Configuration, plan or run ID differs in {other}")
        require(candidate["report"]["allocation"]["host"].split(".")[0] == run.parent.name,
                f"Execution must stay on the node named by its directory: {other}")
    with open_session(path, receipt) as archive:
        spec = json_member(archive, "experiment.json")
        record = spec["metadata"]["experiment"]
        protocol = record["protocol"]
        use = protocol["measurement_use"]
        if not include_validation:
            require(use == "exploratory" or use == "scientific" and protocol["status"] == "registered",
                    "Expected an exploratory or registered scientific execution")
        require(record["id"] == run.parent.parent.name, f"Execution path does not match experiment {record['id']}")
        frozen = json_member(archive, "plan.json")
        require(digest(frozen) == report["plan_sha256"] and member_sha(archive, "plan.csv") == report["plan_csv_sha256"],
                f"Frozen trial plan differs: {path}")
        plan = plan_treatments(ROOT, csv_rows(archive, "plan.csv"), adapter_options(spec))
        require([row["trial_id"] for row in plan] == [trial["trial_id"] for trial in frozen["trials"]],
                f"Frozen CSV trial order differs: {path}")
        for app in record["applications"].values():
            for name, expected in app["catalogs"].items():
                path = ROOT / name
                require(path.resolve().is_relative_to(ROOT) and sha256(path) == expected,
                        f"Local catalog differs from the frozen definition: {name}")
    return Execution(run, inventory, receipts, record, spec["metadata"].get("staged_provenance", {}), report, plan)


def verify_preparation(archive, execution):
    base = "preparation/001"
    native = json_member(archive, f"{base}/design.meta.json")
    require(native["schema"] == "stencil-native-design/1" and
            native["output_sha256"] == member_sha(archive, f"{base}/design.csv") and
            native["reprohpc_plan_sha256"] == execution.report["plan_csv_sha256"],
            "Native preparation differs from the frozen plan")
    design = csv_rows(archive, f"{base}/design.csv")
    require(design == [{key: str(value) for key, value in row.items()} for row in execution.plan],
            "Prepared treatments do not match the canonical strategies")
    expected = execution.experiment["protocol"]["measurement_use"]
    if expected == "scientific":
        expected = "scientific_measurement"
    require(native["measurement_use"] == expected, "Native measurement use differs from the frozen protocol")
    return native["output_sha256"]


# DEC-083: the runner adds the block shape it used, and where the shape came from, to each measured treatment.
BLOCK_RECORD = ("block_shape", "block_source")


@lru_cache(maxsize=None)
def revision_block_table(revision):
    """The block shape table of a project revision. The runner reads it from that revision's source tree."""
    try:
        text = subprocess.run(["git", "-C", str(ROOT), "show", f"{revision}:applications/integration/block-shapes.json"],
                              check=True, capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise ReproError(f"The block shape table of revision {revision} is unavailable") from error
    return json.loads(text)


def verify_block(record, treatment, attempts, revision, location):
    """Check the shape a trial ran with against its source: the planned factor, the code's original shape or the GPU's
    tuned table at the trial's revision."""
    require(set(record) == set(BLOCK_RECORD), f"Incomplete block shape record: {location}")
    shape, source = record["block_shape"], record["block_source"]
    app, strategy = treatment["application"], treatment["strategy_id"]
    table = revision_block_table(revision)
    if "block_shape" in treatment:
        expected = treatment["block_shape"] if source == "factor" else None
    elif source == "original":
        expected = table["original"].get(app)
    elif source == "tuned":
        gpus = {row.get("gpu_name") for row in attempts}
        require(len(gpus) == 1, f"Attempts of one trial ran on different GPU models: {location}")
        expected = table.get("tuned", {}).get(gpus.pop(), {}).get(app, {}).get(strategy)
    else:
        expected = None
    require(expected is not None and shape == expected,
            f"Block shape {shape} ({source}) differs from its source at revision {revision}: {location}")


def achieved_sm_clock(archive, run_dir, members):
    """Mean SM clock of the NVML samples inside the measured region, the window of the runner's NVML summary.

    The runner keeps every sample in nvml_samples.csv and summarizes those with region_start_s <= t_s <= region_end_s
    in result.json (applications/common/nvml_summary.hpp). The recount must reproduce its sample count and clock range,
    or the derived mean would describe another window.
    """
    samples, result = f"{run_dir}/nvml_samples.csv", f"{run_dir}/result.json"
    if samples not in members or result not in members:
        return ""
    nvml = json_member(archive, result).get("nvml") or {}
    start, end = nvml.get("region_start_s"), nvml.get("region_end_s")
    if nvml.get("available") is not True or start is None or end is None:
        return ""
    inside = [row for row in csv_rows(archive, samples) if start <= float(row["t_s"]) <= end]
    clocks = [int(row["sm_clock_mhz"]) for row in inside if int(row["sm_clock_mhz"]) >= 0]
    require(len(inside) == nvml.get("n_samples_in_region") and
            (not clocks or [min(clocks), max(clocks)] == [nvml.get("sm_clock_min_mhz"), nvml.get("sm_clock_max_mhz")]),
            f"NVML samples differ from the region summary: {run_dir}")
    return sum(clocks) / len(clocks) if clocks else ""


def trapezoids(points):
    return sum(0.5 * (low + high) * (t1 - t0) for (t0, low), (t1, high) in zip(points, points[1:]))


def instant_energy_integral(archive, run_dir, members):
    """Integral of the instant NVML power over the measured region, for the counter check of DEC-084 (DEC-090).

    The runner integrates power_mw, NVML's one-second average on Ampere and later GPUs. It lags the region start and
    biases the integral low by about half a second of the region's power (applications/common/nvml_summary.hpp). The
    recount of that integral over the same samples must reproduce the runner's value before the instant power sampled
    with it is integrated the same way. Without an instant reading in every sample, the row keeps the runner's integral.
    """
    samples, result = f"{run_dir}/nvml_samples.csv", f"{run_dir}/result.json"
    if samples not in members or result not in members:
        return ""
    nvml = json_member(archive, result).get("nvml") or {}
    start, end = nvml.get("region_start_s"), nvml.get("region_end_s")
    recorded = nvml.get("energy_integrated_region_mj")
    if nvml.get("available") is not True or start is None or end is None or recorded is None:
        return ""
    inside = [row for row in csv_rows(archive, samples) if start <= float(row["t_s"]) <= end]
    powered = [row for row in inside if float(row["power_mw"]) >= 0]
    require(math.isclose(trapezoids([(float(row["t_s"]), float(row["power_mw"])) for row in powered]), recorded,
                         rel_tol=1e-9, abs_tol=1e-6), f"NVML samples differ from the region energy integral: {run_dir}")
    instant = [(float(row["t_s"]), float(row.get("power_instant_mw") or -1)) for row in powered]
    if len(instant) < 2 or any(power < 0 for _, power in instant):
        return ""
    return trapezoids(instant)


def native_rows(archive, location, design, trial, result, members, tables):
    trial_meta = json_member(archive, f"{location}/campaign.json")
    require(trial_meta["schema"] == "stencil-native-trial/1" and trial_meta["design_sha256"] == design and
            trial_meta["session"] == result["session"] and trial_meta["git"]["commit"] == result["project_revision"] and
            trial_meta["git"]["dirty"] is False, f"Native trial provenance differs: {location}")
    treatment = {key: str(value) for key, value in trial.items()}
    recorded = trial_meta["design_row"]
    block = {key: recorded[key] for key in BLOCK_RECORD if key in recorded}
    require({key: value for key, value in recorded.items() if key not in BLOCK_RECORD} ==
            {key: value for key, value in treatment.items() if key not in BLOCK_RECORD},
            f"Prepared treatment differs: {location}")
    frozen = {**treatment, **block}
    attempts = csv_rows(archive, f"{location}/runs.csv")
    require(attempts and [int(row["attempt"]) for row in attempts] == list(range(1, len(attempts) + 1)) and
            all(all(row.get(key) == value for key, value in frozen.items()) and row["session"] == result["session"]
                for row in attempts), f"Invalid native attempts or treatment identity: {location}")
    if block or "block_shape" in treatment:
        verify_block(block, treatment, attempts, result["project_revision"], location)
    for index, row in enumerate(attempts, 1):
        run_dir = f"{location}/{row['run_dir']}"
        row.update(result, run_dir=run_dir, final_attempt=index == len(attempts),
                   nvml_sm_clock_mean_mhz=achieved_sm_clock(archive, run_dir, members),
                   nvml_energy_integrated_instant_region_mj=instant_energy_integral(archive, run_dir, members))
        tables["runs_all.csv"].append(row)
        sample_file = f"{run_dir}/evolution.csv"
        if result["reprohpc_accepted"] and sample_file in members:
            tables["evolution_all.csv"].extend({**sample, **result, "run_dir": run_dir, "attempt": index}
                                               for sample in csv_rows(archive, sample_file))
        if row.get("phase") in ("fields", "refinement", "profile"):
            append_probe_tables(archive, run_dir, row, members, tables)
    return attempts[-1]["status"], len(attempts)


def collect_tables(execution, tables):
    identity = {"node": execution.node, "campaign": execution.report["run_id"],
                "target": execution.experiment["target"], "execution": execution.path.name,
                "project_revision": execution.experiment["project_revision"]}
    planned = {row["trial_id"]: {**row, **identity, "attempts": 0, "native_attempts": 0, "state": "not_attempted",
                                 "reprohpc_status": "", "status_final": "", "accepted_session": ""}
               for row in execution.plan}
    native = {row["trial_id"]: row for row in execution.plan}
    verified = list(execution.receipts)
    for item in execution.inventory:
        if item.get("evidence_only"):
            path = execution.path / item["receipt"]
            if any(path == selected for selected, _ in verified):
                continue
            receipt = verify_session(path)
            require(receipt["sha256"] == item["receipt_sha256"], f"Session evidence changed during analysis: {path}")
            verified.append((path, receipt))
    frozen_configuration = None
    for folder, receipt in verified:
        report = receipt["report"]
        completed = set() if report.get("evidence_only") else set(report["completed_rows"])
        session = str(report["session_id"])
        with open_session(folder, receipt) as archive:
            members = set(archive.getnames())
            current = member_sha(archive, "experiment.json")
            if frozen_configuration is None:
                frozen_configuration = current
            require(current == frozen_configuration and report["config_sha256"] == execution.report["config_sha256"],
                    f"Frozen configuration differs: {folder}")
            lock = session_lock(report, json_member(archive, "experiment.json"))
            design = verify_preparation(archive, execution) if "preparation/001/design.meta.json" in members else None
            for trial in report["trials"]:
                coverage = planned[trial["trial_id"]]
                coverage["attempts"] += 1
                state = trial["status"]
                accepted = coverage["run_order"] in completed and state in SETTLED_TRIALS and not trial.get("attempt_path")
                location = f'{trial.get("attempt_path") or "trials/" + trial["trial_id"]}/stencil'
                status = ""
                if f"{location}/runs.csv" in members:
                    require(design is not None, f"Native trial has no verified preparation: {folder}")
                    result = {**identity, "session": session, "job": report["allocation"]["job_id"],
                              "publication": folder.relative_to(execution.path).as_posix(),
                              "reprohpc_status": state, "reprohpc_accepted": accepted,
                              "framework_attempt": trial.get("attempt", 1), "trial_id": trial["trial_id"], **lock}
                    status, count = native_rows(archive, location, design, native[trial["trial_id"]], result, members, tables)
                    coverage["native_attempts"] += count
                if accepted:
                    require(status and coverage["state"] != "accepted", f"Duplicate or missing result for {trial['trial_id']}")
                    coverage.update(state="accepted", status_final=status, reprohpc_status=state, accepted_session=session)
                elif coverage["state"] != "accepted":
                    coverage.update(state="attempted", status_final=status, reprohpc_status=state)
    tables["planned.csv"].extend(planned.values())


def write_table(path, rows):
    if rows:
        columns = list(dict.fromkeys(key for row in rows for key in row))
        with path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def consolidate(runs, output, include_validation=False, *, executions=None):
    require(not output.exists(), f"Choose a new output directory: {output}")
    executions = executions if executions is not None else [verify_execution(run, include_validation) for run in runs]
    selected = [execution for execution in executions if execution.receipts]
    require(bool(selected), "No verified ReproHPC receipts are available for consolidation")
    require(len({execution.node for execution in selected}) == len(selected), "Select one execution per node")
    require(len({(e.experiment["id"], e.experiment["project_revision"], e.report["plan_sha256"],
                  digest(e.experiment.get("design")), digest(e.experiment.get("preregistration"))) for e in selected}) == 1,
            "Executions must share the experiment, project revision, preregistration and trial plan")
    tables = defaultdict(list)
    for execution in selected:
        collect_tables(execution, tables)
    sources = [{"execution": e.path.name, "node": e.node, "target": e.experiment.get("target"),
                "plan_sha256": e.report.get("plan_sha256"), "sessions": e.inventory} for e in executions]
    problems = [{"node": source["node"], "session": session["session"], "state": session["state"]}
                for source in sources for session in source["sessions"] if session["state"] == "unpublished"]
    result = {"schema": "stencil_reprohpc_consolidation/2", "stencil_commit": selected[0].experiment["project_revision"],
              "sources": sources, "problems": problems,
              "rows_by_table": {name: len(rows) for name, rows in tables.items()}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".consolidation-", dir=output.parent) as temp:
        stage = Path(temp) / "tables"
        stage.mkdir()
        for name, rows in tables.items():
            write_table(stage / name, rows)
        write_json(stage / "consolidation.json", result)
        stage.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--include-validation", action="store_true", help="Export technical measurements separately")
    parser.add_argument("--into", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = consolidate(args.runs, args.into, args.include_validation)
    except (ReproError, OSError, KeyError, ValueError) as error:
        parser.exit(2, f"stencil consolidation: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
