"""DEC-049: aliases históricos, seleção de versão e congelamento do catálogo."""
import csv
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "applications" / "shared" / "stencil"))
import common as C
import run_campaign as R
import run_experiment as E
import strategy_registry as V


def test_entire_legacy_catalog_keeps_binary_identity():
    V.verify_legacy()
    for app, rows in C.strategy_registry().items():
        for row in rows:
            strategy, implementation = V.resolve(app, row["id"])
            assert implementation["id"] == row["id"] and implementation["legacy"]
            assert (strategy["numerical"]["rounding"] == "SR") == row["stochastic"]
            assert implementation["minimum_compute_capability"] == row["minimum_compute_capability"]
            assert C.strategy_info(app, row["id"]) == row


@pytest.mark.parametrize("strategy, prefix, last", [("fp16-tensor", "tc16", 10),
                                                     ("fp64-int8-emulated", "tci8fp64", 5)])
def test_fletcher_versions_are_separate_from_strategy(strategy, prefix, last):
    entry, default = V.resolve("fletcher", strategy)
    assert default["id"] == prefix and default["kernel_version"] == 1
    for version in range(2, last + 1):
        binary = f"{prefix}v{version}"
        assert V.resolve("fletcher", binary) == V.resolve("fletcher", strategy, binary)
        assert V.resolve("fletcher", strategy, binary)[1]["kernel_version"] == version
        assert not V.resolve("fletcher", strategy, binary)[1]["legacy"]
        assert C.strategy_info("fletcher", binary)["minimum_compute_capability"] == 80
    with pytest.raises(ValueError, match="não pertence"):
        V.resolve("fletcher", strategy, "fp32")
    with pytest.raises(ValueError, match="desconhecida"):
        V.resolve("hotspot3d", prefix + "v2")


def test_implementations_preserve_mechanisms():
    assert V.resolve("hotspot3d", "tce5m2")[0] != V.resolve("hotspot3d", "emue5m2")[0]
    assert V.resolve("hotspot3d", "fp32t2")[0] != V.resolve("hotspot3d", "fp32")[0]
    assert V.resolve("hotspot3d", "fp32dt2")[0] == V.resolve("hotspot3d", "fp32d")[0]
    assert V.resolve("hotspot3d", "fp32dt4")[1]["steps_per_tile"] == 4
    assert V.resolve("fletcher", "bf16diff")[0] == V.resolve("fletcher", "bf16")[0]
    assert V.resolve("fletcher", "bf16legacy")[0]["active"] is False
    assert V.resolve("fletcher", "dp4afp64")[1]["unit"] == "dp4a"


def test_inconsistent_catalog(tmp_path):
    data = json.loads(V.CATALOG.read_text())
    data["applications"]["fletcher"][0]["default_implementation"] = "bogus"
    path = tmp_path / "catalog.json"
    C.write_json(path, data)
    with pytest.raises(ValueError, match="padrão ausente"):
        V.indexes(path)


def canonical_row():
    entry, binary = V.resolve("fletcher", "fp16-tensor", "tc16v8")
    return {"run_order": "1", "design_row": "1", "application": "fletcher", "precision": binary["id"],
            "strategy_id": entry["id"], "implementation_id": binary["id"], "kernel_version": "8",
            "strategy_label": entry["label"], "workload_id": "fl-tti-unified-smoke", "replicate": "1",
            "cuda_graph": "0", "rounding_seed": "123", "stochastic": "FALSE"}


@pytest.mark.parametrize("field, value", [("strategy_id", "fp32"), ("implementation_id", "tc16"),
                                           ("kernel_version", "1"), ("strategy_label", "FP64"),
                                           ("stochastic", "TRUE")])
def test_reject_mixed_up_identity(field, value):
    row = dict(canonical_row(), **{field: value})
    with pytest.raises(SystemExit, match="linha 1"):
        R.validate_design([row], C.load_workloads(C.workload_catalogs()))


def launch(tmp_path, monkeypatch, platform_settings):
    row = canonical_row()
    design = tmp_path / "design.csv"
    with design.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    metadata = {"schema": "unified_stencil_experiment/2", "set": "smoke", "smoke_warmup_ms": 20,
                "constants": {"cuda_graph": False}, "measurement_use": "automation_validation_only",
                "registry_sha256": C.sha256(V.LEGACY), "strategy_catalog_sha256": C.sha256(V.CATALOG)}
    C.write_json(design.with_suffix(".meta.json"), metadata)
    build = tmp_path / "build"
    for precision in ("fp64", "tc16v8"):
        exe = Path(C.executable(build, "fletcher", precision))
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text(precision)
        exe.chmod(0o700)
    (build / "stencil_compare").touch()
    platform = tmp_path / "platform.json"
    C.write_json(platform, platform_settings)
    cli = ["--design", str(design), "--build-dir", str(build), "--platform", str(platform),
           "--campaign-id", "canonical", "--output-root", str(tmp_path)]
    monkeypatch.setattr(C, "device_uuid", lambda *a: "fixture")
    monkeypatch.setattr(C, "collect_environment", lambda *a: None)
    monkeypatch.setattr(E, "source_snapshot", lambda: {})
    monkeypatch.setattr(E, "Evidence", lambda *a: None)
    monkeypatch.setattr(R.Campaign, "controls", lambda *a: ({}, []))
    monkeypatch.setattr(R.Campaign, "record_controls", lambda *a: None)
    campaign = E.UnifiedCampaign(R.argument_parser().parse_args(cli))
    return campaign, cli, build, metadata, design, row


def test_design_launch_snapshot_and_resume(tmp_path, monkeypatch):
    campaign, cli, build, metadata, design, row = launch(tmp_path, monkeypatch, {})
    wid = row["workload_id"]
    legacy_command = C.command(str(build), campaign.workloads[wid], "tc16v8", "run", "rid", "0", warmup_ms=20.0)
    assert campaign.command(wid, row["precision"], "run", "rid") == legacy_command
    campaign.prepare()
    snapshot = Path(campaign.dir) / "inputs" / "strategy-catalog.json"
    assert C.sha256(snapshot) == metadata["strategy_catalog_sha256"]
    assert V.resolve("fletcher", "tc16v8", path=snapshot)[0]["id"] == "fp16-tensor"
    assert C.load_json(campaign.meta_path)["binary_sha256"]["fletcher:tc16v8"] == C.sha256(legacy_command[0])
    snapshot.write_text("{}")
    with pytest.raises(SystemExit, match="entrada diferente"):
        E.UnifiedCampaign(R.argument_parser().parse_args(cli + ["--resume"])).prepare()
    C.write_json(design.with_suffix(".meta.json"), dict(metadata, strategy_catalog_sha256="wrong"))
    with pytest.raises(SystemExit, match="revisão do catálogo"):
        E.UnifiedCampaign(R.argument_parser().parse_args(cli))


def test_delegated_campaign_records_hashes_without_copies(tmp_path, monkeypatch):
    campaign, _, build, metadata, _, _ = launch(tmp_path, monkeypatch, {"controls": {"reprohpc_record": "controls.json"}})
    monkeypatch.setattr(R.os, "sched_getaffinity", lambda _pid: {2, 3}, raising=False)
    campaign.prepare()
    directory = Path(campaign.dir)
    assert not any((directory / name).exists() for name in ("inputs", "binaries", "sources.tar.gz", "source_hashes.json"))
    meta = C.load_json(campaign.meta_path)
    assert (meta["frozen_binaries"], meta["source_archive"], campaign.build) == (None, None, str(build))
    assert meta["inputs_sha256"]["strategy-catalog.json"] == metadata["strategy_catalog_sha256"]
    assert meta["strategy_registry_sha256"] == C.sha256(C.STRATEGY_REGISTRY)
