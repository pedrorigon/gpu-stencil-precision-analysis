"""Synthetic evidence exercises the untimed scope and its R products before collection."""

import csv
from collections import defaultdict
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "applications/integration"))
from numerical.probe_tables import append_probe_tables  # noqa: E402


def write_profile_fixture(directory):
    tables = defaultdict(list)
    header = ("ID,dram__bytes_read.sum,dram__bytes_write.sum,lts__t_bytes.sum,launch__registers_per_thread\n"
              ",byte,byte,byte,register/thread\n")
    units = dict(zip(header.splitlines()[0].split(",")[1:], header.splitlines()[1].split(",")[1:]))
    for trial, implementation, counts, buffers in (
        ("t1", "fp32", "0,600,400,1400,32\n", 800),
        ("t2", "fp16s", "0,n/a,n/a,n/a,n/a\n", 400),
    ):
        row = {"node": "fixture", "workload_id": "w", "application": "hotspot3d", "strategy_id": implementation,
               "implementation_id": implementation, "trial_id": trial, "attempt": 1, "session": "0001",
               "reprohpc_accepted": True, "phase": "profile", "status": "ok"}
        receipt = {"phase": "profile", "status": "ok", "timing_comparable": False, "units": units,
                   "cache": "warm", "launches": 1, "point_steps_per_launch": 100,
                   "app_device_bytes": buffers, "l2_cache_bytes": 400}
        with BytesIO() as data:
            with tarfile.open(fileobj=data, mode="w") as archive:
                for name, contents in (("run/receipt.json", json.dumps(receipt)), ("run/ncu_raw.csv", header + counts)):
                    source = BytesIO(contents.encode())
                    info = tarfile.TarInfo(name)
                    info.size = len(source.getbuffer())
                    archive.addfile(info, source)
            data.seek(0)
            with tarfile.open(fileobj=data, mode="r") as archive:
                append_probe_tables(archive, "run", row, set(archive.getnames()), tables)
    for name, rows in tables.items():
        with (directory / name).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="requires the analysis environment")
@pytest.mark.parametrize(("operation", "figure"), (
    ("fields", "incrementos.png"), ("refinement", "ordem.png"), ("profile", "trafego.png")))
def test_evidence_notebook_products(tmp_path, operation, figure):
    if operation == "fields":
        (tmp_path / "runs_all.csv").write_text(
            "reprohpc_accepted,status,acc_criterion_pass,implementation_id,application,acc_nonfinite_reference,"
            "acc_n_compared,acc_n_compared_interior,acc_q_n_compared_interior,acc_q_nonfinite_reference\n"
            "True,ok,True,fp16d,hotspot3d,0,100,,,\n"
            "False,compare_missing,,bf16d,hotspot3d,,,,,\n"
            "True,ok,False,fp16d,hotspot3d,1,99,,,\n"
            "True,ok,False,fp16d,hotspot3d,0,100,,,\n"
            "True,ok,False,fp16s,fletcher,0,130,100,99,1\n"
            "True,ok,False,fp16s,fletcher,0,130,100,,0\n"
            "True,ok,True,fp32,fletcher,0,130,100,100,0\n")
        (tmp_path / "evolution_all.csv").write_text(
            "node,trial_id,application,field,implementation_id,step,time_s,rmse,nonfinite_candidate,nonfinite_reference\n"
            "fixture,t,hotspot3d,temperature,fp16d,1,0.1,0.003,0,0\n"
            "fixture,t,hotspot3d,temperature,fp16d,2,0.2,0.004,0,0\n"
            "fixture,f,fletcher,p,fp16d,1,0.1,0.001,0,0\n"
            "fixture,f,fletcher,p,fp16d,2,0.2,0.002,1,0\n"
            "fixture,f,fletcher,p,fp16d,3,0.3,0.003,0,0\n"
            "fixture,f,fletcher,q,fp16d,1,0.1,0.015,0,0\n"
            "fixture,f,fletcher,q,fp16d,2,0.2,0.018,0,0\n")
        (tmp_path / "increment_samples.csv").write_text(
            "node,workload_id,implementation_id,trial_id,seed,step,state,increment,sum,stored,rn,sr,gap,in_domain,scale_k_per_unit\n"
            "fixture,w,fp16d,t,101,1,1,0.125,1.125,1,1,1.5,0.5,1,1\n"
            "fixture,w,fp16d,t,101,1,1,0.25,1.25,1,1,1.5,0.5,1,1\n"
            "fixture,w,fp16d,t,101,1,1,0.00000001,1,1,1,1,0.5,1,1\n")
    elif operation == "refinement":
        (tmp_path / "refinement_estimates.csv").write_text(
            "application,workload_id,field,time_order,space_order,status\n"
            "fletcher,temporal,p,1.98,,incomplete_refinement\n"
            "fletcher,temporal,q,2.02,,incomplete_refinement\n"
            "hotspot3d,horizontal,temperature,1.02,1.91,estimated\n")
    else:
        write_profile_fixture(tmp_path)
    out = tmp_path / "products"
    result = subprocess.run(["Rscript", "analysis/numerical/evidence.R", str(tmp_path), str(out), operation],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (out / "figures" / figure).stat().st_size > 100
    assert (out / "figures" / figure).with_suffix(".pdf").read_bytes().startswith(b"%PDF-")
    if operation == "fields":
        for app in ("hotspot3d", "fletcher"):
            assert (out / f"figures/trajetorias-{app}.png").stat().st_size > 100
        with (out / "tables/adequacao.csv").open(newline="") as stream:
            adequacy = list(csv.DictReader(stream))
        assert [(row["adequacy"], row["adequacy_reason"]) for row in adequacy] == [
            ("atende DEC-046", "critério histórico"), ("indeterminada", "coleta indisponível"),
            ("indeterminada", "referência não finita"), ("fora da DEC-046", "critério histórico"),
            ("indeterminada", "referência não finita"), ("indeterminada", "suporte da referência indeterminado"),
            ("atende DEC-046", "critério histórico")]
        with (out / "tables/incrementos.csv").open(newline="") as stream:
            below = next(row for row in csv.DictReader(stream) if row["interval"] == "abaixo de meia distância")
        assert below["soma_perdida"] == "1" and below["chegam_escrita"] == "1"
        assert float(below["rn_erro_apos_soma_k"]) == -0.125
        assert float(below["sr_erro_apos_soma_k"]) == 0.375
    if operation == "profile":
        with (out / "tables/trafego.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert [(r["trial_id"], r["hierarquia"], r["bytes_por_ponto_passo"]) for r in rows] == [
            ("t1", "DRAM", "10"), ("t1", "L2", "14"), ("t2", "DRAM", "NA"), ("t2", "L2", "NA")]
        assert [r["buffers_sobre_l2"] for r in rows] == ["2", "2", "1", "1"]
        with (out / "tables/recursos.csv").open(newline="") as stream:
            registers = [r for r in csv.DictReader(stream) if r["metric"] == "launch__registers_per_thread"]
        assert [(r["value"], r["reason"]) for r in registers] == [("32", "NA"), ("NA", "counter_missing")]


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="requires the analysis environment")
def test_logical_format_grid_products(tmp_path):
    """V20 (A1 and C2): the final error of each logical format against its bits, parsed from the strategy id."""
    columns = ("node,trial_id,reprohpc_accepted,status,acc_criterion_pass,application,strategy_id,implementation_id,"
               "rounding_seed,acc_nonfinite_reference,acc_n_compared,acc_n_compared_interior,acc_q_n_compared_interior,"
               "acc_q_nonfinite_reference,acc_max_abs_error,acc_max_abs_error_rel_running_plane_max_interior,"
               "acc_q_max_abs_error_rel_running_plane_max_interior,acc_relative_l2_error_interior,acc_q_relative_l2_error_interior,"
               "acc_rmse")
    rows = ["fixture,t1,True,ok,False,fletcher,logical-state-e8m7,exmy-state-e8m7,1,0,130,100,100,0,,0.3,0.25,0.02,0.03,",
            "fixture,t2,True,ok,True,fletcher,logical-state-e8m10,exmy-state-e8m10,1,0,130,100,100,0,,0.03,0.04,,,",
            "fixture,t3,True,ok,True,fletcher,logical-coefficients-e5m10-dt2,exmynd-coefficients-e5m10,1,0,130,100,100,0,,"
            "0.001,0.002,,,",
            "fixture,t4,True,ok,False,hotspot3d,logical-state-e3m2-finite-sr,exmyd-state-e3m2-finite-sr,7,0,100,,,,5.0,,,,,0.9",
            "fixture,t5,True,ok,False,hotspot3d,logical-increment-e5m3,exmyd-increment-e5m3,7,0,100,,,,0.2,,,,,",
            "fixture,t6,True,ok,True,hotspot3d,fp64,fp64,7,0,100,,,,0,,,,,",
            "fixture,t7,True,ok,True,fletcher,logical-state-e8m9-coefficients-e8m7,exmy-state-e8m9-coefficients-e8m7,1,0,"
            "130,100,100,0,,0.06,0.07,0.004,0.005,"]
    (tmp_path / "runs_all.csv").write_text("\n".join([columns, *rows]) + "\n")
    # Store diagnostics: the largest fraction over the state fields of a trial, counts summed; the increment
    # conversion of HotSpot3D (t5) has its own columns; t2 and t3 have no diagnostics.
    (tmp_path / "numerical_diagnostics.csv").write_text(
        "node,trial_id,field,stores,nonfinite_before_store,out_of_range_before_store,nonzero_rounded_to_zero,"
        "nonzero_update_rounded_away,max_binary_exponent_before_store,saturated_count\n"
        "fixture,t1,p,100,0,0,2,10,0,\n"
        "fixture,t1,q,100,0,1,4,5,1,\n"
        "fixture,t4,temperature,200,0,3,0,150,11,0\n"
        "fixture,t5,temperature,400,0,0,0,0,9,0\n"
        "fixture,t5,increment,400,0,2,100,100,3,0\n")
    out = tmp_path / "products"
    result = subprocess.run(["Rscript", "analysis/numerical/evidence.R", str(tmp_path), str(out), "fields"],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    with (out / "tables/grade_em.csv").open(newline="") as stream:
        grid = {row["strategy_id"]: row for row in csv.DictReader(stream)}
    assert set(grid) == {"logical-state-e8m7", "logical-state-e8m10", "logical-coefficients-e5m10-dt2",
                         "logical-state-e3m2-finite-sr", "logical-increment-e5m3", "logical-state-e8m9-coefficients-e8m7"}
    cell = grid["logical-state-e8m9-coefficients-e8m7"]
    assert (cell["component"], cell["e"], cell["m"], cell["coefficients_e"], cell["coefficients_m"], cell["rounding"],
            float(cell["error"]), float(cell["l2_p"]), float(cell["l2_q"])) == \
        ("cross", "8", "9", "8", "7", "RN", 0.07, 0.004, 0.005)
    assert float(grid["logical-state-e3m2-finite-sr"]["rmse"]) == 0.9 and grid["logical-state-e8m7"]["coefficients_m"] == "NA"
    state = grid["logical-state-e8m7"]
    assert (state["component"], state["e"], state["m"], state["bits"], state["specials"], state["rounding"]) == \
        ("state", "8", "7", "16", "IEEE", "RN")
    assert float(state["error"]) == 0.3 and float(state["limit"]) == 0.1 and state["adequacy"] == "fora da DEC-046"
    assert grid["logical-coefficients-e5m10-dt2"]["dt2"] == "TRUE"
    assert float(grid["logical-coefficients-e5m10-dt2"]["error"]) == 0.002
    hotspot = grid["logical-state-e3m2-finite-sr"]
    assert (hotspot["specials"], hotspot["rounding"], hotspot["bits"], float(hotspot["limit"])) == ("finito", "SR", "6", 0.001)
    assert float(hotspot["error"]) == 5.0 and grid["logical-increment-e5m3"]["component"] == "increment"
    assert (state["trial_id"], float(state["update_lost_fraction"]), float(state["rounded_to_zero_fraction"]),
            state["out_of_range_stores"], state["nonfinite_stores"], state["saturated_final"]) == \
        ("t1", 0.1, 0.04, "1", "0", "NA")
    assert (float(hotspot["update_lost_fraction"]), hotspot["out_of_range_stores"], hotspot["saturated_final"]) == \
        (0.75, "3", "0")
    increment = grid["logical-increment-e5m3"]
    assert (increment["update_lost_fraction"], float(increment["increment_zeroed_fraction"]),
            increment["increment_out_of_range"]) == ("0", 0.25, "2")
    assert (state["increment_zeroed_fraction"], grid["logical-state-e8m10"]["update_lost_fraction"]) == ("NA", "NA")
    for app in ("fletcher", "hotspot3d"):
        assert (out / f"figures/grade-em-{app}.png").stat().st_size > 100


def test_fields_rows_export_the_candidate_store_diagnostics():
    """Each field of the candidate's numerical diagnostics becomes one row, with the final saturation count."""
    row = {"node": "fixture", "workload_id": "w", "application": "fletcher", "strategy_id": "logical-state-e8m8",
           "implementation_id": "exmy-state-e8m8", "trial_id": "t1", "attempt": 1, "session": "0001",
           "reprohpc_accepted": True, "phase": "fields", "status": "ok", "rounding_seed": "1"}
    receipt = {"phase": "fields", "status": "ok", "timing_comparable": False}
    counts = {"stores": 100, "nonfinite_before_store": 0, "out_of_range_before_store": 0, "nonzero_rounded_to_zero": 2,
              "nonzero_update_rounded_away": 3, "max_binary_exponent_before_store": 0}
    result = {"numerical_diagnostics": {"scope": "time_step_state_conversion", "p": counts,
                                        "q": {**counts, "nonzero_update_rounded_away": 7}},
              "output": {"saturated_count": 0}}
    tables = defaultdict(list)
    with BytesIO() as data:
        with tarfile.open(fileobj=data, mode="w") as archive:
            for name, contents in (("run/receipt.json", receipt), ("run/candidate/result.json", result)):
                source = BytesIO(json.dumps(contents).encode())
                info = tarfile.TarInfo(name)
                info.size = len(source.getbuffer())
                archive.addfile(info, source)
        data.seek(0)
        with tarfile.open(fileobj=data, mode="r") as archive:
            append_probe_tables(archive, "run", row, set(archive.getnames()), tables)
    rows = tables["numerical_diagnostics.csv"]
    assert [(r["field"], r["nonzero_update_rounded_away"], r["saturated_count"], r["trial_id"]) for r in rows] == [
        ("p", 3, 0, "t1"), ("q", 7, 0, "t1")]
    assert "seed" not in rows[0]
    assert "update_gap.csv" not in tables


def test_fields_rows_export_the_update_gap_histogram():
    """A logical-format field with an update gap histogram becomes one row per log2 band, with its predictions."""
    row = {"node": "fixture", "workload_id": "w", "application": "hotspot3d", "strategy_id": "logical-state-e5m10",
           "implementation_id": "exmyd-state-e5m10", "trial_id": "t2", "attempt": 1, "session": "0001",
           "reprohpc_accepted": True, "phase": "fields", "status": "ok", "rounding_seed": "9"}
    receipt = {"phase": "fields", "status": "ok", "timing_comparable": False}
    edges = list(range(-12, 5))
    attempts, lost = [0] * 18, [0] * 18
    attempts[3], lost[3], attempts[14] = 5, 5, 2
    counts = {"stores": 10, "nonfinite_before_store": 0, "out_of_range_before_store": 0, "nonzero_rounded_to_zero": 0,
              "nonzero_update_rounded_away": 6, "max_binary_exponent_before_store": 3,
              "update_gap": {"log2_edges": edges, "attempts": attempts, "lost": lost, "saturated": 1,
                             "predicted_lost_nearest": 5, "expected_lost_stochastic": 4.5}}
    result = {"numerical_diagnostics": {"scope": "time_step_state_conversion", "temperature": counts},
              "output": {"saturated_count": 0}}
    tables = defaultdict(list)
    with BytesIO() as data:
        with tarfile.open(fileobj=data, mode="w") as archive:
            for name, contents in (("run/receipt.json", receipt), ("run/candidate/result.json", result)):
                source = BytesIO(json.dumps(contents).encode())
                info = tarfile.TarInfo(name)
                info.size = len(source.getbuffer())
                archive.addfile(info, source)
        data.seek(0)
        with tarfile.open(fileobj=data, mode="r") as archive:
            append_probe_tables(archive, "run", row, set(archive.getnames()), tables)
    rows = tables["update_gap.csv"]
    assert len(rows) == 18 and {r["field"] for r in rows} == {"temperature"} and {r["seed"] for r in rows} == {"9"}
    assert (rows[0]["log2_low"], rows[0]["log2_high"], rows[17]["log2_low"], rows[17]["log2_high"]) == (None, -12, 4, None)
    assert (rows[3]["log2_low"], rows[3]["log2_high"], rows[3]["attempts"], rows[3]["lost"]) == (-10, -9, 5, 5)
    assert (rows[14]["attempts"], rows[14]["lost"], rows[14]["saturated"], rows[14]["predicted_lost_nearest"],
            rows[14]["expected_lost_stochastic"]) == (2, 0, 1, 5, 4.5)
    assert tables["numerical_diagnostics.csv"][0]["nonzero_update_rounded_away"] == 6
