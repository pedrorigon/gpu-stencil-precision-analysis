"""Finalize explicit local ReproHPC executions and render the corresponding Quarto notebook."""

import argparse
from hashlib import sha256 as hash_bytes
import json
import os
from pathlib import Path
import platform
import re
import subprocess
from tempfile import TemporaryDirectory

from reprohpc.analyses import result_directory, run_analysis
from reprohpc.api import ReproError, read_json, require, sha256, write_json
from reprohpc.campaign import events, record
from reprohpc.io import digest, locked
from reprohpc.specs import load_specification

from factorial.consolidate import consolidate, verify_execution


ROOT = Path(__file__).resolve().parents[1]
PILOT = "precision-replication-pilot"
BUDGET, SECONDARY = "precision-tradeoff", "precision-tradeoff-fixed-lock"  # DEC-081 and DEC-091
BOUNDARIES = "stencil-boundaries-plan/1"  # X1: registered H3 and H4 tests on untimed fields (DEC-094)
PLACEMENT = "stencil-placement-triage/1"  # V21: losses, bias and SR/RN ratios by quantization position (DEC-095)
PLACEMENT_PLAN = "stencil-placement-plan/1"  # X2: the same tables plus the registered H1 and H2 tests (DEC-097)
CONFIRMATORY = (BOUNDARIES, PLACEMENT_PLAN)
FACTORIAL = "factorial_analysis_plan/1"
REVISION = re.compile(r"[0-9a-f]{40}")
CLOSED = {"published", "closed", "evidence_published"}


def evidence_operation(spec):
    arguments = spec.document.get("execution", {}).get("arguments", [])
    for operation in ("fields", "refinement", "profile"):
        if f"--operation={operation}" in arguments:
            return operation
    return None


def boundaries_plan(spec):
    """The registered hypothesis plan of a scientific fields experiment (X1 boundaries, X2 placement), or None for a
    technical validation."""
    directory = getattr(spec, "directory", None)
    path = Path(directory) / "analysis-plan.json" if directory is not None else None
    if evidence_operation(spec) != "fields" or path is None or not path.is_file():
        return None
    return path if read_json(path).get("schema") in CONFIRMATORY else None


def evidence_plan(spec):
    """The analysis plan a fields experiment registers next to its definition (X1 boundaries, V21 placement), or None
    when the preregistration itself is the plan (V20 and the other technical validations)."""
    directory = getattr(spec, "directory", None)
    path = Path(directory) / "analysis-plan.json" if directory is not None else None
    if evidence_operation(spec) != "fields" or path is None or not path.is_file():
        return None
    return path if read_json(path).get("schema") in (BOUNDARIES, PLACEMENT, PLACEMENT_PLAN) else None


def analytical_use(spec, operation, validation):
    """How a snapshot may be read: fields experiments with a boundaries plan (X1) are confirmatory, other untimed
    evidence is exploratory, and validations and the pilot keep their own uses."""
    if spec.id == PILOT:
        return "pilot_sizing"
    if validation:
        return "validation"
    return "exploratory" if operation and boundaries_plan(spec) is None else "confirmatory"


def e3_plan(spec):
    """The Etapa 3 timing plan (DEC-102): a factorial plan with an `e3` section, whose nodes are the session level of the
    pooled model. Its executions share one target, one execution per node. None for every other experiment."""
    directory = getattr(spec, "directory", None)
    path = Path(directory) / "analysis-plan.json" if directory is not None else None
    if evidence_operation(spec) is not None or path is None or not path.is_file():
        return None
    plan = read_json(path)
    return plan if plan.get("schema") == FACTORIAL and isinstance(plan.get("e3"), dict) else None


def command(*args, capture=False, env=None):
    return subprocess.run(args, cwd=ROOT, check=True, text=True, stdout=subprocess.PIPE if capture else None,
                          env=env).stdout


# The notebooks print Portuguese text from R. Under the C locale of a bare shell, knitr escapes every accented
# character (<U+00E1>), so the render always runs with a UTF-8 locale.
RENDER_ENV = {**os.environ, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}


def frozen_bytes(revision, path):
    require(REVISION.fullmatch(revision), "Execution has no complete project revision")
    result = subprocess.run(["git", "show", f"{revision}:{path}"], cwd=ROOT, capture_output=True)
    require(result.returncode == 0, f"Cannot read {path} from frozen revision {revision}")
    return result.stdout


def committed(revision, path):
    return hash_bytes(frozen_bytes(revision, path)).hexdigest()


def exists_at(revision, path):
    require(REVISION.fullmatch(revision), "Execution has no complete project revision")
    return subprocess.run(["git", "cat-file", "-e", f"{revision}:{path}"], cwd=ROOT, capture_output=True).returncode == 0


def git_text(*args):
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    require(result.returncode == 0, f"git {' '.join(args)} failed: {result.stderr.strip()[-500:]}")
    return result.stdout.strip()


def later_plan(revision, plan):
    """An E3 plan registered after its executions started (DEC-102, emenda 4): accepted when the commit that added it
    descends from the execution revision and the file has not changed since that commit. The commit and its time go to
    the snapshot, so the reader sees when the plan was fixed against the collection."""
    added = git_text("log", "--diff-filter=A", "--format=%H %cI", "--", plan).splitlines()
    require(len(added) == 1, f"The analysis plan must have been added exactly once: {plan}")
    commit, when = added[0].split()
    require(subprocess.run(["git", "merge-base", "--is-ancestor", revision, commit], cwd=ROOT).returncode == 0,
            "The analysis plan was added before the execution revision or outside its history")
    changes = git_text("log", "--format=%H", f"{commit}..HEAD", "--", plan)
    require(not changes and sha256(ROOT / plan) == committed(commit, plan),
            "The analysis plan changed after it was registered")
    return {"path": plan, "sha256": sha256(ROOT / plan), "commit": commit, "committed": when, "after_execution": True}


def relocations():
    """Paths moved after an execution froze them (DEC-080). Frozen receipts keep the original paths."""
    path = ROOT / "validations/relocations.json"
    return read_json(path)["paths"] if path.is_file() else {}


def comparable(document, moved):
    """A definition without its storage layout and with relocated protocol paths, for comparison across a move."""
    value = json.loads(json.dumps(document))
    value.pop("layout", None)
    protocol = value.get("protocol", {})
    if "preregistration" in protocol:
        protocol["preregistration"] = moved.get(protocol["preregistration"], protocol["preregistration"])
    return value


def verify_definition(spec, execution, plan_path):
    entry = execution.experiment
    prereg = entry["preregistration"]
    current = spec.document["protocol"]
    moved = relocations()
    require(entry["id"] == spec.id and comparable({"protocol": entry["protocol"]}, moved)["protocol"] == current and
            moved.get(prereg["path"], prereg["path"]) == current.get("preregistration") and
            entry["target"] in spec.document["targets"],
            "The local protocol differs from the verified execution")
    exploratory = (spec.id == PILOT or evidence_operation(spec) is not None and boundaries_plan(spec) is None or
                   e3_plan(spec) is not None and spec.directory.parent == ROOT / "validations")
    require(current["measurement_use"] == ("exploratory" if exploratory else "scientific"),
            "Technical validation is outside the scientific notebook")
    if spec.id != PILOT:
        require(current["status"] == "registered", "Scientific collection requires a registered protocol")
    revision = entry["project_revision"]
    inputs = [entry["specification"], prereg]
    if spec.document["design"]["source"] == "csv":
        inputs.append(entry["design"])
    require(execution.provenance.get("revision") == revision and all(
        item["path"] in execution.provenance.get("definitions", []) for item in inputs),
        "The worker did not verify the protocol inputs against the execution revision")
    for item in inputs:
        frozen = item["path"]
        path = ROOT / moved.get(frozen, frozen)
        require(path.resolve().is_relative_to(ROOT) and item["sha256"] == committed(revision, frozen),
                f"Frozen input differs: {frozen}")
        if item is entry["specification"] and frozen in moved:
            # A relocated definition may only gain its storage layout and the new protocol path.
            require(comparable(read_json(path), moved) ==
                    comparable(json.loads(frozen_bytes(revision, frozen)), moved), f"Relocated definition differs: {frozen}")
        else:
            require(sha256(path) == item["sha256"], f"Frozen input differs: {frozen}")
    plan = plan_path.relative_to(ROOT).as_posix()
    if e3_plan(spec) is not None and not exists_at(revision, plan):
        later_plan(revision, plan)
        return prereg
    if not exists_at(revision, plan):
        # An execution frozen before the relocation committed its plan under the original path.
        plan = next((old for old, new in moved.items() if new == plan), plan)
    require(sha256(plan_path) == committed(revision, plan), "The analysis plan differs from the one committed with the execution")
    return prereg


def files_sha(directory, omit=()):
    return {p.relative_to(directory).as_posix(): sha256(p) for p in sorted(directory.rglob("*"))
            if p.is_file() and p.relative_to(directory).as_posix() not in omit}


def is_closed(execution):
    reports = [receipt["report"] for _, receipt in execution.receipts]
    completed = {row for report in reports for row in report["completed_rows"]}
    return any(report["state"] == "completed" for report in reports) and (
        completed == {row["run_order"] for row in execution.plan}
        and all(session["publication_state"] in CLOSED for session in execution.inventory))


def per_run_products(spec, execution):
    if not is_closed(execution):
        return []
    expected = [{"path": p.relative_to(execution.path).as_posix(), "sha256": r["sha256"]} for p, r in execution.receipts]
    basename = "diagnostics"
    folder = result_directory(spec, execution.path, basename)
    if not folder.exists():
        run_analysis(spec, execution.path, basename)
    manifest = read_json(folder / "manifest.json")
    require(manifest == files_sha(folder, ("manifest.json",)) and read_json(folder / "inputs.json")["sources"] == expected,
            f"The declared diagnostics differ from the selected execution: {folder}")
    return [{"analysis": basename, "path": folder.relative_to(ROOT).as_posix(), "sha256": sha256(folder / "manifest.json")}]


def add_campaign_entries(selected, ledgers):
    entries = []
    for target, directory in sorted(ledgers.items()):
        require(target in selected and is_closed(selected[target]), f"Campaign recording requires a closed execution for {target}")
        execution = selected[target]
        chain = events(directory)
        comparison = digest(execution.inventory)
        matches = [event for event in chain if event["type"] == "execution" and
                   event["payload"]["inventory_sha256"] == comparison and event["payload"]["execution"] == execution.path.name]
        event = matches[0] if matches else record(directory, execution.path)
        entries.append({"target": target, "definition": event["payload"]["definition"], "execution": event["sha256"]})
    return entries


def fetch(spec, target, execution, deployment, host):
    args = ["--deployment", str(deployment)] if deployment else []
    args += ["--from", host] if host else []
    fetched = json.loads(command("reprohpc", "experiment", "fetch", str(spec.directory), "--target", target,
                                 "--execution", execution, *args, capture=True))["executions"]
    require(len(fetched) == 1, "Select an execution ID unique to one node")
    return ROOT / spec.layout["raw"] / spec.id / fetched[0]["node"] / fetched[0]["execution"]


def notebook_project(spec):
    """Validations render in their own Quarto site; the scientific diary keeps the experiments (DEC-080)."""
    return ROOT / ("validations" if (ROOT / "validations" / spec.id / "index.qmd").is_file() else "lab-notebook")


def code_sha():
    paths = [*(ROOT / "analysis").rglob("*"), *(ROOT / "lab-notebook").rglob("*")]
    paths += [p for p in (ROOT / "validations").rglob("*")
              if p.suffix in (".qmd", ".R", ".yml") and p.relative_to(ROOT / "validations").parts[0] not in ("results", "raw-output")]
    paths += [ROOT / name for name in ("docs/09-plano-de-analise.md", "applications/integration/dispatch.py",
                                       "applications/integration/strategy_registry.py")]
    return {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted(paths)
            if p.is_file() and p.suffix in (".py", ".R", ".csv", ".qmd", ".yml", ".md")
            and not any(part in ("_site", ".quarto", "_freeze", "__pycache__") for part in p.relative_to(ROOT).parts)}


def analysis_tools():
    r = command("Rscript", "-e",
                'cat(R.version.string, "\\n"); for (p in c("nlme","dplyr","tidyr","readr","purrr","stringr","ggplot2","scales","jsonlite","digest","knitr","rmarkdown","base64enc","htmltools")) '
                'cat(p, as.character(utils::packageVersion(p)), "\\n")', capture=True).splitlines()
    pandoc = command("quarto", "pandoc", "--version", capture=True).splitlines()[0]
    return {"R": r, "Python": platform.python_version(), "Pandoc": pandoc,
            "Quarto": command("quarto", "--version", capture=True).strip()}


def make_snapshot(spec, runs, plan_path, ledgers):
    executions = [verify_execution(path) for path in sorted(runs)]
    selected = {}
    # The Etapa 3 executions share one target, one per node (DEC-102): the node keys the selection and the scope.
    pooled = e3_plan(spec)
    for execution in executions:
        if execution.receipts:
            verify_definition(spec, execution, plan_path)
            key = execution.node if pooled else execution.experiment["target"]
            require(key not in selected, f"Select one execution per {'node' if pooled else 'target'}: {key}")
            selected[key] = execution
    require(spec.id != PILOT or len(executions) == 1, "D4 sizes the pilot on one pinned node")
    operation = evidence_operation(spec)
    if pooled:
        expected = sorted(pooled["e3"]["nodes"])
        require(set(selected) <= set(expected), f"Executions outside the plan's nodes: {sorted(set(selected) - set(expected))}")
    else:
        expected = list(selected) if (spec.id == PILOT or operation) and selected else sorted(spec.document["targets"])
    registration = None
    if pooled and selected:
        revisions = {e.experiment["project_revision"] for e in selected.values()}
        require(len(revisions) == 1, "The node executions must share one project revision")
        revision, plan = revisions.pop(), plan_path.relative_to(ROOT).as_posix()
        registration = None if exists_at(revision, plan) else later_plan(revision, plan)
    source = [{"execution": spec.relative(e.path), "target": e.experiment.get("target"),
               "revision": e.experiment.get("project_revision"), "plan_sha256": e.report.get("plan_sha256"),
               "completed": is_closed(e), "inventory": e.inventory, "derived": per_run_products(spec, e)}
              for e in executions]
    prereg = ROOT / spec.document["protocol"]["preregistration"]
    complete = all(item["completed"] for item in source) and set(selected) == set(expected)
    dirty = command("git", "status", "--porcelain", "--untracked-files=all", "--", "analysis", "applications",
                    "lab-notebook", "experiments", "validations", ":(exclude)validations/raw-output",
                    ":(exclude)validations/results", "flake.nix", "flake.lock", capture=True)
    framework = command("git", "-C", str(ROOT / "reprohpc"), "rev-parse", "HEAD", capture=True).strip()
    validation = spec.directory.parent == ROOT / "validations"
    current = {"schema": "stencil-analysis-snapshot/1", "experiment": spec.id, "expected_targets": expected,
               "scope_complete": complete,
               "analytical_use": analytical_use(spec, operation, validation),
               "preregistration": {"path": spec.relative(prereg), "sha256": sha256(prereg)},
               "analysis_plan": {"path": spec.relative(plan_path), "sha256": sha256(plan_path),
                                 **({"registration": registration} if registration else {})},
               "sources": source, "results_root": spec.layout["results"], "campaign_events": add_campaign_entries(selected, ledgers),
               "analysis_code": code_sha(), "analysis_revision": command("git", "rev-parse", "HEAD", capture=True).strip(),
               "analysis_dirty": bool(dirty), "reprohpc_revision": framework, "environment": analysis_tools(),
               "environment_lock_sha256": sha256(ROOT / "flake.lock")}
    if operation:
        current["evidence_operation"] = operation
    return executions, current


def budget_reference(spec, path):
    """The X6 analysis whose time ratios the fixed-lock secondary contrasts (DEC-091): an intact snapshot with ratios."""
    directory = Path(os.path.abspath(path))
    manifest = directory / "snapshot.json"
    require(directory.is_relative_to(ROOT) and manifest.is_file(), f"Not an analysis snapshot in the project: {path}")
    snapshot = read_json(manifest)
    require(snapshot.get("schema") == "stencil-analysis-snapshot/1" and snapshot.get("experiment") == BUDGET,
            "The budget analysis must be a snapshot of X6 (precision-tradeoff)")
    require(snapshot.get("outputs") == files_sha(directory, ("snapshot.json",)),
            "The budget analysis changed since its snapshot")
    require((directory / "factorial/tables/t1_razoes_tempo.csv").is_file(), "The budget analysis has no time ratios")
    return {"path": spec.relative(directory), "sha256": sha256(manifest), "scope_complete": snapshot["scope_complete"]}


def derive(spec, executions, snapshot, plan_path):
    derived = ROOT / spec.layout["results"] / spec.id / "analyses"
    derived.mkdir(parents=True, exist_ok=True)
    key = digest(snapshot)
    output = derived / key
    with locked(derived / f".{key}.lock"):
        if output.exists():
            existing = read_json(output / "snapshot.json")
            require({key: value for key, value in existing.items() if key != "outputs"} == snapshot and
                    existing["outputs"] == files_sha(output, ("snapshot.json",)), "Existing analysis snapshot differs")
        else:
            with TemporaryDirectory(prefix=".analysis-", dir=derived) as tmp:
                stage = Path(tmp) / key
                stage.mkdir()
                if any(e.receipts for e in executions):
                    native = stage / "native"
                    consolidate([], native, executions=executions)
                    if operation := snapshot.get("evidence_operation"):
                        command("Rscript", "analysis/numerical/evidence.R", str(native), str(stage / "evidence"), operation)
                        if plan_path is not None and plan_path.suffix == ".json" and \
                                read_json(plan_path).get("schema") == BOUNDARIES:
                            grid = stage / "evidence" / "tables" / "grade_em.csv"
                            require(grid.is_file(), "The boundaries analysis needs the E/M grid table")
                            command("Rscript", "analysis/numerical/boundaries.R", str(grid), str(plan_path),
                                    str(stage / "boundaries"))
                        elif plan_path is not None and plan_path.suffix == ".json" and \
                                read_json(plan_path).get("schema") in (PLACEMENT, PLACEMENT_PLAN):
                            require((stage / "evidence" / "tables" / "grade_em.csv").is_file(),
                                    "The placement analysis needs the E/M grid table")
                            command("Rscript", "analysis/numerical/placement.R", str(native), str(stage / "evidence"),
                                    str(plan_path), str(stage / "placement"))
                    else:
                        options = ["--replicate-rule-only"] if spec.id == PILOT else []
                        if snapshot["scope_complete"]:
                            options.append("--scope-complete")
                        command("Rscript", "analysis/factorial/run.R", "--input", str(native), "--output", str(stage),
                                "--id", "factorial", "--plan", str(plan_path), *options)
                        if budget := snapshot.get("budget_analysis"):
                            command("Rscript", "analysis/factorial/regime_contrast.R", "--budget",
                                    str(ROOT / budget["path"] / "factorial"), "--fixed", str(stage / "factorial"),
                                    "--plan", str(plan_path), "--output", str(stage / "contrast" / "tables"))
                        if e3_plan(spec) is not None:
                            # DEC-102: the pooled model (node as session) and the registered H1 to H3 of the Etapa 3.
                            command("Rscript", "analysis/e3/run.R", "--input", str(native), "--output", str(stage),
                                    "--plan", str(plan_path), *(["--scope-complete"] if snapshot["scope_complete"] else []))
                write_json(stage / "snapshot.json", {**snapshot, "outputs": files_sha(stage)})
                stage.rename(output)
    return output


def render(spec, output):
    notebook = notebook_project(spec)
    target = notebook / "_site" / spec.id / output.name
    target.parent.mkdir(parents=True, exist_ok=True)
    with locked(target.parent / f".{output.name}.lock"):
        manifest = output / "snapshot.json"
        proof = "render-manifest.json"
        if (target / spec.id / "index.html").is_file():
            existing = read_json(target / proof)
            require(existing["analysis_sha256"] == sha256(manifest) and
                    existing["files"] == files_sha(target, (proof,)), "Existing Quarto render differs")
            return target
        require(not target.exists(), f"Incomplete render destination: {target}")
        with TemporaryDirectory(prefix="quarto-", dir=target.parent) as tmp:
            stage = Path(tmp)
            params = stage / "params.json"
            write_json(params, {"experiment": spec.id, "snapshot": str(manifest), "snapshot_sha256": sha256(manifest)})
            command("quarto", "render", str(notebook), "--execute-params", str(params),
                    "--output-dir", str(stage / "rendered"), env=RENDER_ENV)
            result = stage / "rendered"
            require((result / spec.id / "index.html").is_file(), "Quarto did not render the selected notebook")
            write_json(result / proof, {"analysis_sha256": sha256(manifest), "files": files_sha(result)})
            result.rename(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    parser.add_argument("--run", action="append", type=Path, default=[], help="Verified local execution (repeatable)")
    parser.add_argument("--target", help="Optionally fetch one known execution using ReproHPC")
    parser.add_argument("--execution", help="Exact execution ID for --target")
    parser.add_argument("--deployment", type=Path)
    parser.add_argument("--from", dest="host")
    parser.add_argument("--campaign", action="append", default=[], metavar="TARGET=DIRECTORY",
                        help="Record the closed execution in an existing ReproHPC ledger")
    parser.add_argument("--budget-analysis", type=Path,
                        help="X6 analysis snapshot whose time ratios the fixed-lock secondary contrasts (DEC-091)")
    args = parser.parse_args()
    try:
        spec = load_specification(args.experiment)
        require(spec.root == ROOT and spec.directory.parent in (ROOT / "experiments", ROOT / "validations") and
                "preregistration" in spec.document["protocol"],
                "Choose a registered definition in experiments/ or validations/")
        require(args.target is not None if args.execution or args.deployment or args.host else True,
                "Fetching options require --target")
        require((args.budget_analysis is not None) == (spec.id == SECONDARY),
                "The fixed-lock secondary needs --budget-analysis, and only it accepts one (DEC-091)")
        runs = list(args.run)
        if args.target:
            require(args.execution and (args.deployment or args.host), "Fetching requires --execution and --from or --deployment")
            runs.append(fetch(spec, args.target, args.execution, args.deployment, args.host))
        require(runs, "Select at least one exact run directory or use --target with --execution")
        raw = ROOT / spec.layout["raw"] / spec.id
        runs = sorted({Path(os.path.abspath(path)) for path in runs})
        for run in runs:
            require(run.is_relative_to(raw) and run.resolve() == run and len(run.relative_to(raw).parts) == 2,
                    f"Expected {raw}/NODE/EXECUTION without symlinks: {run}")
        ledgers = {}
        for value in args.campaign:
            target, sep, path = value.partition("=")
            require(sep and path and target not in ledgers, "Supply one --campaign TARGET=DIRECTORY per target")
            ledgers[target] = Path(path).resolve()
        if spec.id == PILOT:
            plan_path = ROOT / "experiments/precision-tradeoff/analysis-plan.json"
        elif evidence_operation(spec) and evidence_plan(spec) is None:
            plan_path = ROOT / spec.document["protocol"]["preregistration"]
        else:
            plan_path = spec.directory / "analysis-plan.json"
        lock_dir = ROOT / ".reprohpc/analysis"
        lock_dir.mkdir(parents=True, exist_ok=True)
        with locked(lock_dir / f"{spec.id}.lock"):
            executions, snapshot = make_snapshot(spec, runs, plan_path, ledgers)
            if args.budget_analysis is not None:
                # The X6 analysis enters the identity of this snapshot: another edition gives another contrast.
                snapshot["budget_analysis"] = budget_reference(spec, args.budget_analysis)
            output = derive(spec, executions, snapshot, plan_path)
            site = render(spec, output)
        print(json.dumps({"analysis": spec.relative(output), "notebook": spec.relative(site / spec.id / "index.html"),
                          "scope_complete": snapshot["scope_complete"]}, ensure_ascii=False))
    except (ReproError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"stencil finalization: {error}\n")


if __name__ == "__main__":
    main()
