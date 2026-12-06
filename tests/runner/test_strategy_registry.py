"""The canonical catalogue preserves explicit scientific and binary identities."""

import copy
import json
from pathlib import Path

import pytest

import common as C
from dispatch import plan_treatments
import strategy_registry as registry

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("name, prefix, last", [("fp16-tensor", "tc16", 10), ("fp64-int8-emulated", "tci8fp64", 5)])
def test_versions_are_selected_only_within_the_strategy(name, prefix, last):
    _, default = registry.resolve("fletcher", name)
    assert default["id"] == prefix and default["kernel_version"] == 1
    for version in range(2, last + 1):
        binary = f"{prefix}v{version}"
        assert registry.resolve("fletcher", name, binary)[1]["kernel_version"] == version
    with pytest.raises(ValueError, match="does not belong"):
        registry.resolve("fletcher", name, "fp32")
    with pytest.raises(ValueError, match="Unknown or inactive"):
        registry.resolve("fletcher", prefix + "v2")


def test_canonical_ids_obey_scope_and_keep_defaults():
    assert registry.resolve("fletcher", "bf16-difference")[1]["id"] == "bf16"
    assert registry.resolve("fletcher", "e4m3-state")[1]["id"] == "fp8e4m3s"
    assert registry.resolve("hotspot3d", "e4m3-state")[1]["id"] == "fp8e4m3s"
    assert any(not item["active"] for item in registry.strategies().values())
    for (app, name), strategy in registry.strategies().items():
        if not strategy["active"]:
            with pytest.raises(ValueError, match="inactive"):
                registry.resolve(app, name)


def test_missing_binary_is_rejected(tmp_path):
    data = json.loads(registry.CATALOG.read_text())
    data["applications"]["fletcher"][0]["default_implementation"] = "missing"
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Missing default implementation"):
        registry.strategies(path)


def test_stochastic_replicates_always_collect_accuracy():
    (app, name), _ = next((key, s) for key, s in registry.strategies().items()
                          if key[0] == "fletcher" and s["active"] and s["numerical"]["rounding"] == "SR")
    plan = [{"run_order": "1", "trial_id": "r2", "replicate": "2", "seed": "18446744073709551615",
             "application": app, "workload_id": "fl-tti-unified-smoke", "strategy_id": name}]
    row, = plan_treatments(ROOT, plan)
    assert row["rounding_seed"] == plan[0]["seed"]
    assert row["accuracy"] == 1 and row["stochastic"] == "TRUE"


# Schema /3 (A1 and C2): an implementation can run another binary with options, as the logical E/M formats do.
def _logical(base, strategy_id, implementation_id, binary, arguments):
    entry = copy.deepcopy(base)
    implementation = copy.deepcopy(base["implementations"][0])
    implementation.update(id=implementation_id, binary=binary, arguments=arguments)
    entry.update(id=strategy_id, default_implementation=implementation_id, implementations=[implementation])
    return entry


def _catalogue(tmp_path, schema, extra, name="catalog.json"):
    data = json.loads(registry.CATALOG.read_text())
    data["schema"] = schema
    for application, entry in extra:
        data["applications"][application].append(entry)
    path = tmp_path / name
    path.write_text(json.dumps(data))
    return path


def _base(application, strategy_id):
    data = json.loads(registry.CATALOG.read_text())
    return next(item for item in data["applications"][application] if item["id"] == strategy_id)


def test_schema_3_runs_a_binary_with_arguments(tmp_path, monkeypatch):
    fletcher = _logical(_base("fletcher", "fp32"), "e5m10-state-logical", "exmy-s-e5m10", "exmy",
                        ["--state-format", "e5m10"])
    hotspot = _logical(_base("hotspot3d", "fp32"), "e4m7-state-logical", "exmyd-s-e4m7-sr", "exmyd",
                       ["--state-format", "e4m7", "--state-rounding", "stochastic"])
    path = _catalogue(tmp_path, registry.SCHEMA_ARGUMENTS, [("fletcher", fletcher), ("hotspot3d", hotspot)])
    assert registry.resolve("fletcher", "e5m10-state-logical", path=path)[1]["id"] == "exmy-s-e5m10"
    assert registry.invocation("fletcher", "exmy-s-e5m10", path) == ("exmy", ("--state-format", "e5m10"))
    monkeypatch.setattr(registry, "CATALOG", path)
    workloads = C.load_workloads(C.workload_catalogs())
    assert C.executable("/b", "fletcher", "exmy-s-e5m10") == "/b/fletcher_exmy/fletcher_CUDA"
    command = C.command("/b", workloads["fl-tti-c184-a16-t0.5"], "exmy-s-e5m10", "/o", "r", 0, extra=["--x"])
    assert command[0] == "/b/fletcher_exmy/fletcher_CUDA" and command[-3:] == ["--state-format", "e5m10", "--x"]
    command = C.command("/b", workloads["hs3d-512x512x8-s5000"], "exmyd-s-e4m7-sr", "/o", "r", 0)
    assert command[:3] == ["/b/hotspot3d", "--precision", "exmyd"]
    assert command[-4:] == ["--state-format", "e4m7", "--state-rounding", "stochastic"]
    # The registered implementations keep the historical rule: the id is the binary, without options.
    assert C.executable("/b", "fletcher", "bf16") == "/b/fletcher_bf16/fletcher_CUDA"
    assert C.command("/b", workloads["hs3d-512x512x8-s5000"], "fp16s", "/o", "r", 0)[:3] == ["/b/hotspot3d", "--precision", "fp16s"]


def test_implementations_without_a_binary_map_to_themselves():
    """Every implementation registered before schema 3, X6's included, still runs the binary named by its id."""
    catalogue = json.loads(registry.CATALOG.read_text())
    for application, entries in catalogue["applications"].items():
        for item in (i for entry in entries for i in entry["implementations"]):
            expected = (item.get("binary", item["id"]), tuple(item.get("arguments", ())))
            assert registry.invocation(application, item["id"]) == expected
            if "binary" not in item:
                assert expected == (item["id"], ())
    assert registry.invocation("fletcher", "not-in-the-catalogue") == ("not-in-the-catalogue", ())


@pytest.mark.parametrize("schema, binary, arguments, match", [
    (registry.SCHEMA, "exmy", ["--state-format", "e5m10"], "need schema"),
    (registry.SCHEMA_ARGUMENTS, "Exmy", [], "Invalid implementation binary"),
    (registry.SCHEMA_ARGUMENTS, "exmy", "--state-format e5m10", "Invalid implementation arguments"),
    (registry.SCHEMA_ARGUMENTS, "exmy", ["--state-format", ""], "Invalid implementation arguments"),
    (registry.SCHEMA_ARGUMENTS, "exmy", ["--state-format", " e5m10"], "Invalid implementation arguments"),
])
def test_schema_3_fields_are_checked(tmp_path, schema, binary, arguments, match):
    entry = _logical(_base("fletcher", "fp32"), "e5m10-state-logical", "exmy-s-e5m10", binary, arguments)
    with pytest.raises(ValueError, match=match):
        registry.strategies(_catalogue(tmp_path, schema, [("fletcher", entry)]))


def test_schema_3_rejects_two_ids_for_the_same_run(tmp_path):
    a = _logical(_base("fletcher", "fp32"), "e5m10-state-logical", "exmy-s-e5m10", "exmy", ["--state-format", "e5m10"])
    b = _logical(_base("fletcher", "fp32"), "e5m10-state-copy", "exmy-s-e5m10-copy", "exmy", ["--state-format", "e5m10"])
    with pytest.raises(ValueError, match="Repeated binary and arguments"):
        registry.strategies(_catalogue(tmp_path, registry.SCHEMA_ARGUMENTS, [("fletcher", a), ("fletcher", b)]))
