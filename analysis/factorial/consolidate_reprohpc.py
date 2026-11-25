"""Convert verified ReproHPC stencil receipts into native analysis tables."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from reprohpc.api import ReproError, open_session, published_attempts, require, verify_session, write_json

SETTLED = ("ok", "invalid_terminal", "censored")
TABLES = {"runs.csv": "runs_all.csv", "validation.csv": "validation_all.csv",
          "sentinels.csv": "sentinels_all.csv"}


def csv_rows(archive, name: str) -> list[dict]:
    stream = archive.extractfile(name)
    require(stream is not None, f"Expected a regular table: {name}")
    with TextIOWrapper(stream, encoding="utf-8", newline="") as text:
        return list(csv.DictReader(text))


def campaign_tables(archive, prefix: str) -> dict:
    tables = defaultdict(list)
    names = archive.getnames()
    for name, table in TABLES.items():
        path = f"{prefix}/{name}"
        if path in names:
            tables[table] = csv_rows(archive, path)
    for name in names:
        if name.startswith(f"{prefix}/runs/") and name.endswith("/evolution.csv"):
            run_dir = str(Path(name).parent.relative_to(prefix))
            tables["evolution_all.csv"].extend(dict(row, run_dir=run_dir) for row in csv_rows(archive, name))
    return tables


def consolidate(runs: list[Path], output: Path, include_validation: bool = False) -> dict:
    require(not output.exists(), f"Choose a new output directory: {output} already exists")
    tables = defaultdict(list)
    sources = []
    problems = []
    common_identity = None
    used_ranges = set()
    campaigns = {}
    generated_design = {}
    for run in runs:
        require(run.is_dir(), f"Campaign directory does not exist: {run}")
        published = published_attempts(run)
        published_names = {path.name for path in published}
        for marker in sorted(run.glob(".started/*.json")):
            if not published_names.intersection((f"session-{marker.stem}", f"attempt-{marker.stem}")):
                sources.append({"directory": str(marker), "state": "unpublished"})
                problems.append(f"Missing receipt: {marker}")
        for session in sorted(set(published) | set(run.glob("session-*"))):
            if not (session / "receipt.json").is_file():
                sources.append({"directory": str(session), "state": "unpublished"})
                problems.append(f"Missing receipt: {session}")
                continue
            receipt = verify_session(session)
            report = receipt["report"]
            source = {"directory": str(session), "job": report["allocation"]["job_id"],
                      "node": report["allocation"]["host"], "sha256": receipt["sha256"],
                      "state": report["state"], "included_blocks": [], "other_attempts": []}
            sources.append(source)
            with open_session(session, receipt) as archive:
                config = json.load(archive.extractfile("experiment.json"))
                metadata = config["metadata"]
                if not include_validation and (experiment := metadata.get("experiment")):
                    protocol = experiment["protocol"]
                    require(protocol["status"] == "registered" and protocol["measurement_use"] == "scientific",
                            "Only a registered scientific experiment enters the primary analysis; "
                            "use --include-validation for separate exploratory analysis")
                row_mode = "completed_rows" in report
                if row_mode:
                    planned_rows = {row["trial_id"]: int(row["run_order"]) for row in csv_rows(archive, "plan.csv")}
                    if report["completed_rows"]:
                        current = {name: archive.extractfile(f"preparation/001/{name}").read()
                                   for name in ("design.csv", "design.meta.json")}
                        native_meta = json.loads(current["design.meta.json"])
                        require(native_meta["output_sha256"] == sha256(current["design.csv"]).hexdigest() and
                                native_meta["reprohpc_plan_sha256"] == report["plan_csv_sha256"],
                                f"Native design does not match the ReproHPC plan in {session}")
                        require(include_validation or native_meta["measurement_use"] == "scientific_measurement",
                                "This is a validation run; use --include-validation to export it separately")
                        require(not generated_design or generated_design == current, "Native treatment plans differ")
                        generated_design = current
                else:
                    require(metadata.get("measurement_use") == "reprohpc_native",
                            f"{session} does not contain a native stencil campaign")
                    batch_map = metadata["native_batches"]
                node = source["node"]
                job = source["job"]
                campaign = report["run_id"]
                for trial in report["trials"]:
                    block = trial["block"]
                    if row_mode:
                        first = last = planned_rows[trial["trial_id"]]
                        eligible = first in report["completed_rows"]
                    else:
                        require(1 <= block <= len(batch_map), f"Invalid native batch in {session}: {block}")
                        first, last = map(int, batch_map[block - 1]["run_order"].split(".."))
                        eligible = block in report["completed_blocks"]
                    # Final failures and censored rows are results too (docs/09, section 4); other attempts stay listed.
                    if not eligible or trial["status"] not in SETTLED:
                        source["other_attempts"].append(trial["trial_id"])
                        continue
                    prefix = f"trials/{trial['trial_id']}/stencil"
                    native = json.load(archive.extractfile(f"{prefix}/campaign.json"))
                    identity = (native["git"]["commit"], native["design_sha256"])
                    if common_identity is None:
                        common_identity = identity
                    require(identity == common_identity, "Native design and commit must match across inputs")
                    planned = f"{first}..{last}"
                    require(1 <= first <= last, f"Invalid native range in {session}: {planned}")
                    orders = set(range(first, last + 1))
                    ids = {(node, order) for order in orders}
                    require(not (used_ranges & ids), f"Repeated accepted native rows for {node}: {planned}")
                    require(campaigns.setdefault(node, campaign) == campaign,
                            f"Select one campaign for {node} before consolidating")
                    used_ranges |= ids
                    tables_at_batch = campaign_tables(archive, prefix)
                    rows = tables_at_batch["runs_all.csv"]
                    require({int(row["run_order"]) for row in rows} == orders,
                            f"Native rows differ from the planned range: {planned}")
                    last_row = {row["run_order"]: row for row in rows}
                    for name, records in tables_at_batch.items():
                        for row in records:
                            item = dict(row, node=node, campaign=campaign, native_session=row.get("session", ""),
                                        session=job, reprohpc_trial=trial["trial_id"], reprohpc_status=trial["status"])
                            if row.get("run_dir"):
                                item["run_dir"] = f"{prefix}/{row['run_dir']}"
                            if name == "runs_all.csv":
                                item["final_attempt"] = str(last_row[row["run_order"]] is row)
                            tables[name].append(item)
                    if row_mode:
                        source.setdefault("included_rows", []).append(first)
                    elif block not in source["included_blocks"]:
                        source["included_blocks"].append(block)
    require(bool(tables["runs_all.csv"]), "No verified native blocks available")
    result = {"schema": "stencil_reprohpc_consolidation/1", "stencil_commit": common_identity[0],
              "design_sha256": common_identity[1], "sources": sources, "problems": problems,
              "rows_by_table": {name: len(rows) for name, rows in tables.items()}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".reprohpc-consolidation-", dir=output.parent) as temp:
        staging = Path(temp) / "tables"
        staging.mkdir()
        for name, rows in tables.items():
            if not rows:
                continue
            columns = list(dict.fromkeys(key for row in rows for key in row))
            with (staging / name).open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=columns)
                writer.writeheader()
                writer.writerows(rows)
        for name, content in generated_design.items():
            (staging / name).write_bytes(content)
        write_json(staging / "consolidation.json", result)
        staging.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--include-validation", action="store_true", help="Export a smoke or validation run separately")
    parser.add_argument("--into", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = consolidate(args.runs, args.into, args.include_validation)
    except (ReproError, OSError, KeyError, ValueError, tarfile.TarError) as error:
        parser.exit(2, f"stencil consolidation: {error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
