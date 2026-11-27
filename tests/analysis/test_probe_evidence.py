"""Synthetic evidence exercises the untimed scope and its R products before collection."""

import csv
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="requires the analysis environment")
@pytest.mark.parametrize(("operation", "figure"), (
    ("fields", "incrementos.png"), ("refinement", "ordem.png"), ("profile", "trafego.png")))
def test_evidence_notebook_products(tmp_path, operation, figure):
    if operation == "fields":
        (tmp_path / "runs_all.csv").write_text(
            "reprohpc_accepted,status,acc_criterion_pass,implementation_id\nTrue,ok,True,fp16d\nFalse,compare_missing,,bf16d\n")
        (tmp_path / "evolution_all.csv").write_text(
            "node,trial_id,application,field,implementation_id,step,time_s,rmse,nonfinite_candidate,nonfinite_reference\n"
            "fixture,t,hotspot3d,temperature,fp16d,1,0.1,0.003,0,0\nfixture,t,hotspot3d,temperature,fp16d,2,0.2,0.004,0,0\n")
        (tmp_path / "increment_samples.csv").write_text(
            "node,workload_id,implementation_id,trial_id,seed,step,state,increment,sum,stored,rn,sr,gap,in_domain,scale_k_per_unit\n"
            "fixture,w,fp16d,t,101,1,1,0.125,1.125,1,1,1.5,0.5,1,1\n"
            "fixture,w,fp16d,t,101,1,1,0.25,1.25,1,1,1.5,0.5,1,1\n")
    elif operation == "refinement":
        (tmp_path / "refinement_estimates.csv").write_text(
            "application,workload_id,field,time_order,status\nfletcher,w,p,2,incomplete_refinement\n"
            "fletcher,w,q,,incomplete_refinement\n")
    else:
        (tmp_path / "profile_counters.csv").write_text(
            "node,workload_id,trial_id,implementation_id,launch,cache,point_steps,metric,value,unit,reason\n"
            "fixture,w,t1,fp32,1,warm,100,dram__bytes_read.sum,600,byte,\n"
            "fixture,w,t1,fp32,1,warm,100,dram__bytes_write.sum,400,byte,\n"
            "fixture,w,t1,fp32,1,warm,100,lts__t_bytes.sum,1400,byte,\n"
            "fixture,w,t2,fp16s,1,warm,100,dram__bytes_read.sum,,byte,counter_missing\n")
    out = tmp_path / "products"
    result = subprocess.run(["Rscript", "analysis/numerical/evidence.R", str(tmp_path), str(out), operation],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (out / "figures" / figure).stat().st_size > 100
    if operation == "profile":
        with (out / "tables/trafego.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert [(r["trial_id"], r["hierarquia"], r["bytes_por_ponto_passo"]) for r in rows] == [
            ("t1", "DRAM", "10"), ("t1", "L2", "14"), ("t2", "DRAM", "NA"), ("t2", "L2", "NA")]
