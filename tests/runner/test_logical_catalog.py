"""Catalogue entries of the run-time logical E/M formats (A1 and C2; applications/integration/logical_formats.py)."""

import json

import pytest

import common as C
import logical_formats as L
import strategy_registry as registry


def logical_entries():
    catalogue = json.loads(registry.CATALOG.read_text())
    return [(application, entry) for application in catalogue["applications"]
            for entry in L.logical(catalogue, application)]


def test_catalogue_holds_exactly_the_generated_entries():
    assert L.check()
    assert {app: len(L.logical(json.loads(registry.CATALOG.read_text()), app)) for app in ("fletcher", "hotspot3d")} == \
        {"fletcher": 45 + 25 + 21, "hotspot3d": 57 + 10}  # V20, the X1 cross (DEC-094) and the V21 grid (DEC-095)


def test_v21_covers_both_positions_with_both_roundings():
    """V21 (DEC-095): Fletcher original write with SR, C1 state and half-step increment at E8M5-E8M11 with RN and SR,
    the C1 FP32 control, and the HotSpot3D state at E8M10-E8M22 with RN and SR."""
    catalogue = json.loads(registry.CATALOG.read_text())
    fletcher = {entry["id"]: entry for entry in L.logical(catalogue, "fletcher")}
    for m in (5, 7, 9, 11):
        assert f"logical-state-e8m{m}-sr" in fletcher
        for component in ("state", "increment"):
            for tail in ("", "-sr"):
                assert f"logical-c1-{component}-e8m{m}{tail}" in fletcher
    assert "logical-c1-state-e8m23" in fletcher
    binary, arguments = registry.invocation("fletcher", "exmyi-increment-e8m9-sr")
    assert (binary, list(arguments)) == ("exmyi", ["--increment-format", "e8m9", "--increment-rounding", "stochastic"])
    numerical = fletcher["logical-c1-increment-e8m9-sr"]["numerical"]
    assert (numerical["storage"], numerical["increment"], numerical["state_bits_per_value"], numerical["formulation"]) == \
        ("fp32", "logical-e8m9", 32, "leapfrog-incremental")
    hotspot = {entry["id"] for entry in L.logical(catalogue, "hotspot3d")}
    assert {f"logical-state-e8m{m}{tail}" for m in (10, 13, 16, 19, 22) for tail in ("", "-sr")} <= hotspot
    control = registry.resolve("fletcher", "fp64-c1")[1]
    assert registry.invocation("fletcher", control["id"]) == ("fp64i", ())


def test_x1_cross_covers_both_transitions_with_both_formats():
    """H3 of X1: state E8M7-E8M11 x coefficients E8M5-E8M9 around the V20 transitions, one run each."""
    catalogue = json.loads(registry.CATALOG.read_text())
    cells = {entry["id"]: entry for entry in L.logical(catalogue, "fletcher") if "-coefficients-" in entry["id"]
             and entry["id"].startswith("logical-state-")}
    assert sorted(cells) == sorted(f"logical-state-e8m{s}-coefficients-e8m{c}" for s in range(7, 12) for c in range(5, 10))
    binary, arguments = registry.invocation("fletcher", "exmy-state-e8m9-coefficients-e8m7")
    assert (binary, list(arguments)) == ("exmy", ["--state-format", "e8m9", "--state-rounding", "nearest",
                                            "--model-format", "e8m7"])
    numerical = cells["logical-state-e8m9-coefficients-e8m7"]["numerical"]
    assert (numerical["storage"], numerical["coefficients"], numerical["state_bits_per_value"]) == \
        ("logical-e8m9", "logical-e8m7", 18)


@pytest.mark.parametrize("fmt, bits, label", [("e5m10", 16, "E5M10"), ("e8m23", 32, "E8M23"),
                                              ("e2m1-finite", 4, "E2M1 finito"), ("e4m12-fn", 17, "E4M12 FN")])
def test_format_names_follow_the_binaries(fmt, bits, label):
    assert L.bits(fmt) == bits and L.label(fmt) == label


@pytest.mark.parametrize("fmt", ["e9m3", "e5m24", "e8m7-fn", "e8m7-finite", "e5m10-ieee", "e05m10", "E5M10", "e1m3"])
def test_format_names_outside_the_binaries_are_refused(fmt):
    with pytest.raises(ValueError):
        L.parse(fmt)


def test_every_entry_runs_its_format_with_the_declared_rounding():
    for application, entry in logical_entries():
        item, = entry["implementations"]
        binary, arguments = registry.invocation(application, item["id"])
        options = dict(zip(arguments[::2], arguments[1::2]))
        assert len(arguments) == 2 * len(options)
        numerical = entry["numerical"]
        stochastic = "stochastic" in options.values()
        assert (numerical["rounding"] == "SR") == stochastic, entry["id"]
        assert registry.resolve(application, entry["id"])[1]["id"] == item["id"]
        if application == "fletcher":
            assert binary in ("exmy", "exmynd", "exmyi") and item["fmad"] == (binary in ("exmy", "exmyi"))
            state, model = options.get("--state-format"), options.get("--model-format")
            increment = options.get("--increment-format")
            assert (increment is not None or entry["id"].startswith("logical-c1-state-")) == (binary == "exmyi")
            if state:
                assert numerical["storage"] == f"logical-{state}" and numerical["state_bits_per_value"] == L.bits(state)
            if model:
                assert numerical["coefficients"] == f"logical-{model}" + ("-dt2" if binary == "exmynd" else "")
            if increment:
                assert numerical["storage"] == "fp32" and numerical["increment"] == f"logical-{increment}"
            assert state or model or increment
        else:
            assert binary == "exmyd" and item["fmad"]
            state, increment = options["--state-format"], options.get("--increment-format")
            assert numerical["storage"] == f"logical-{state}" and numerical["state_bits_per_value"] == L.bits(state)
            assert numerical["increment"] == (f"logical-{increment}" if increment else "fp32")
        for value in (options.get(flag) for flag in ("--state-format", "--model-format", "--increment-format")):
            if value:
                L.parse(value)


def test_commands_carry_the_format_options():
    workloads = C.load_workloads(C.workload_catalogs())
    command = C.command("/b", workloads["fl-tti-c184-a16-t0.5"], "exmy-coefficients-e8m7", "/o", "r", 0)
    assert command[0] == "/b/fletcher_exmy/fletcher_CUDA" and command[-2:] == ["--model-format", "e8m7"]
    command = C.command("/b", workloads["hs3d-512x512x8-s5000"], "exmyd-increment-e5m3-sr", "/o", "r", 0)
    assert command[1:3] == ["--precision", "exmyd"]
    assert command[-8:] == ["--state-format", "e8m23", "--state-rounding", "nearest", "--increment-format", "e5m3",
                            "--increment-rounding", "stochastic"]
