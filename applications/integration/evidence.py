"""Field samples and paired comparisons outside the timed CUDA region."""

import math
from pathlib import Path

import common as C


def sample_spec(workload):
    steps = C.workload_steps(workload)
    stride = max(1, math.ceil(max(int(workload[k]) for k in ("nx", "ny", "nz")) / 32))
    return max(1, round(steps / 10)), stride


def drop_full_state(path, keep_max):
    path = Path(path)
    if not path.exists():
        return ""
    digest = C.sha256(str(path))
    path.with_name(path.name + ".sha256").write_text(f"{digest}  {path.name}\n")
    if path.stat().st_size > keep_max:
        path.unlink()
    return digest


# Amostras do campo (DEC-041): diretório de cada campo; o q do Fletcher só existe com --save-q.
SAMPLE_DIRS = {"hotspot3d": (("temperature", "states"),), "fletcher": (("p", "states"), ("q", "states_q"))}
EVOLUTION_METRICS = ["n", "n_compared", "relative_l2_error", "max_abs_error", "rmse", "mean_abs_error",
                     "reference_l2_norm", "diff_l2_norm", "reference_max_abs", "max_abs_error_rel_reference_max",
                     "nonfinite_candidate", "nonfinite_reference", "bitwise_equal", "error", "mean_signed_error",
                     "amplitude_ratio", "correlation"]


def matching_samples(reference, candidate):
    fields = ("schema", "field", "endianness", "layout", "nx", "ny", "nz", "mx", "my", "mz", "stride", "every",
              "steps", "plane_x", "plane_y", "plane_z", "source_x", "source_y", "source_z", "numerical_contract_version")
    if reference.get("endianness") != "little" or any(reference.get(key) != candidate.get(key) for key in fields):
        return False
    steps = reference.get("steps")
    if not steps or steps != sorted(set(steps)) or any(type(step) is not int or step < 0 for step in steps):
        return False
    # HotSpot3D computes the same geometry and explicit step using FP32 or FP64 coefficients.
    tolerance = 8 * 2**-23 if reference["schema"] == "hotspot3d_field_samples/1" else 0
    return all(math.isclose(reference[key], candidate[key], rel_tol=tolerance) for key in ("dt", "dx", "dy", "dz"))


def error_evolution(build, application, reference_dir, candidate_dir, compare=None):
    """Erro de cada amostra do campo de uma execução contra a amostra da referência FP64 no mesmo passo (DEC-041).

    As amostras são os três planos completos e o volume a cada `stride` pontos, em sequência (o mesmo vetor nas duas
    execuções): as métricas valem para esse conjunto de pontos. Devolve (status, linhas); status: ok,
    reference_missing (referência sem amostras), manifest_mismatch (forma, stride, intervalo ou passos diferentes) ou
    compare_error."""
    compare = compare or C.compare_flat
    rows, status = [], "ok"
    for field, name in SAMPLE_DIRS[application]:
        cand_dir, ref_dir = Path(candidate_dir) / name, Path(reference_dir) / name
        if not (cand_dir / "manifest.json").exists():
            return "candidate_missing", rows
        if not (ref_dir / "manifest.json").exists():
            return "reference_missing", rows
        cman, rman = C.load_json(str(cand_dir / "manifest.json")), C.load_json(str(ref_dir / "manifest.json"))
        if cman.get("field") != field or rman.get("dtype") != "f64" or not matching_samples(rman, cman):
            return "manifest_mismatch", rows
        for step in rman["steps"]:
            name_bin = f"step_{step:08d}.bin"
            out = cand_dir / f"compare_{step:08d}.json"
            metrics = compare(build, str(ref_dir / name_bin), rman["dtype"], str(cand_dir / name_bin), cman["dtype"], str(out))
            if out.exists():
                out.unlink()
            if metrics.get("error") and status == "ok":
                status = "compare_error"
            row = {"field": field, "step": step, "time_s": rman["dt"] * step}
            row.update({k: metrics.get(k, "") for k in EVOLUTION_METRICS})
            rows.append(row)
    return status, rows


def hash_samples(directory):
    """Grava <campo>.sha256 com o SHA-256 de cada amostra do campo de uma execução; devolve as amostras de cada pasta."""
    found = {}
    for name in ("states", "states_q"):
        d = Path(directory) / name
        if not d.is_dir() or d.is_symlink():
            continue
        files = sorted(d.glob("step_*.bin"))
        if files:
            with (Path(directory) / f"{name}.sha256").open("w") as stream:
                for f in files:
                    stream.write(f"{C.sha256(str(f))}  {name}/{f.name}\n")
        found[name] = files
    return found


def drop_samples(directory):
    """Remove as amostras do campo de uma execução depois da comparação; ficam o manifesto e o SHA-256 de cada arquivo."""
    for files in hash_samples(directory).values():
        for f in files:
            f.unlink()


def fields_for(application):
    return ("p", "q") if application == "fletcher" else ("temperature",)


def state_name(field):
    return "final_state_q.bin" if field == "q" else "final_state.bin"
