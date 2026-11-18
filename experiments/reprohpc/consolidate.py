"""Convert verified ReproHPC stencil receipts into native analysis tables."""

import argparse
from collections import defaultdict
import csv
from io import TextIOWrapper
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from reprohpc.config import require
from reprohpc.io import ReproError, verify_session, write_json

TABLES = {"runs.csv": "runs_all.csv", "validation.csv": "validation_all.csv",
          "sentinels.csv": "sentinels_all.csv"}


def csv_rows(archive: tarfile.TarFile, name: str) -> list[dict]:
    stream = archive.extractfile(name)
    require(stream is not None, f"Expected a regular table: {name}")
    with TextIOWrapper(stream, encoding="utf-8", newline="") as text:
        return list(csv.DictReader(text))


def campaign_tables(archive: tarfile.TarFile, prefix: str) -> dict:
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


def consolidate(runs: list[Path], output: Path) -> dict:
    require(not output.exists(), f"Choose a new output directory: {output} already exists")
    tables = defaultdict(list)
    sources = []
    problems = []
    common_identity = None
    used_ranges = set()
    for run in runs:
        require(run.is_dir(), f"Campaign directory does not exist: {run}")
        for session in sorted(run.glob("session-*")):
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
            with tarfile.open(session / receipt["archive"]) as archive:
                config = json.load(archive.extractfile("experiment.json"))
                metadata = config["metadata"]
                require(metadata.get("measurement_use") == "reprohpc_native",
                        f"{session} does not contain a native stencil campaign")
                batch_map = metadata["native_batches"]
                node = source["node"]
                job = source["job"]
                campaign = report["run_id"]
                for trial in report["trials"]:
                    if trial["block"] not in report["completed_blocks"] or trial["status"] != "ok":
                        source["other_attempts"].append(trial["trial_id"])
                        continue
                    prefix = f"trials/{trial['trial_id']}/stencil"
                    native = json.load(archive.extractfile(f"{prefix}/campaign.json"))
                    identity = (native["git"]["commit"], native["design_sha256"])
                    if common_identity is None:
                        common_identity = identity
                    require(identity == common_identity, "Native design and commit must match across inputs")
                    block = trial["block"]
                    require(1 <= block <= len(batch_map), f"Invalid native batch in {session}: {block}")
                    planned = batch_map[block - 1]["run_order"]
                    first, last = map(int, planned.split(".."))
                    require(1 <= first <= last, f"Invalid native range in {session}: {planned}")
                    ids = {(node, order) for order in range(first, last + 1)}
                    require(not (used_ranges & ids), f"Repeated accepted native rows for {node}: {planned}")
                    used_ranges |= ids
                    tables_at_batch = campaign_tables(archive, prefix)
                    rows = tables_at_batch["runs_all.csv"]
                    require({int(row["run_order"]) for row in rows} == {order for _, order in ids},
                            f"Native rows differ from the planned range: {planned}")
                    last_row = {row["run_order"]: row for row in rows}
                    for name, records in tables_at_batch.items():
                        for row in records:
                            item = dict(row, node=node, campaign=campaign, native_session=row.get("session", ""),
                                        session=job, reprohpc_trial=trial["trial_id"])
                            if row.get("run_dir"):
                                item["run_dir"] = f"{prefix}/{row['run_dir']}"
                            if name == "runs_all.csv":
                                item["final_attempt"] = str(last_row[row["run_order"]] is row)
                            tables[name].append(item)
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
        write_json(staging / "consolidation.json", result)
        staging.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--into", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = consolidate(args.runs, args.into)
    except (ReproError, OSError, KeyError, ValueError, tarfile.TarError) as error:
        parser.exit(2, f"stencil consolidation: {error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
