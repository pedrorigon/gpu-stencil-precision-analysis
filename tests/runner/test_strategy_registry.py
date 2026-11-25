"""The canonical catalogue preserves explicit scientific and binary identities."""

import json
from pathlib import Path

import pytest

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
