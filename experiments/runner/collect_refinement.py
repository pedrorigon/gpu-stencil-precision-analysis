#!/usr/bin/env python3
"""Coleta FP64 da DEC-050, fora das regiões cronometradas das campanhas.

As cargas existentes admitem a série temporal. O piloto térmico usa a mesma
função inicial no plano em três malhas com centros coincidentes e camadas fixas.
Os estados, descritores, hashes, comparações e comandos ficam na pasta da coleta.
"""
import argparse
from array import array
from itertools import combinations
import math
from pathlib import Path
import sys

import common as C
from error_limits import refined


SCHEMA = "stencil_refinement/1"
FIELDS = {"fletcher": ("p", "q"), "hotspot3d": ("temperature",)}
HOTSPOT_PILOT = "hs3d-horizontal-24x24x4-s5000"
HOTSPOT_RATIO = 3


def hotspot_pilot(directory, factor):
    """Amostra uma condição inicial suave nos centros. Potência nula em toda a família."""
    nx = ny = 24 * factor
    nz = 4
    temperature = directory / "temperature.txt"
    power = directory / "power.txt"
    directory.mkdir(parents=True)
    x_mode = [math.cos(2 * math.pi * (i + 0.5) / nx) for i in range(nx)]
    with temperature.open("w") as temp:
        for j in range(ny):
            y_mode = math.cos(math.pi * (j + 0.5) / ny)
            for x in x_mode:
                temp.write(f"{325 + 10 * x * y_mode:.17g}\n" * nz)
    power.write_text("0\n" * (nx * ny * nz))
    return {
        "application": "hotspot3d", "workload_id": HOTSPOT_PILOT, "input": "rodinia",
        "nx": nx, "ny": ny, "nz": nz, "steps": 5000,
        "temp_file": str(temperature), "power_file": str(power),
    }


def temporal_workload(workload, level):
    """Mantém escala e entradas. Para o HotSpot a opção dt_scale é emitida uma vez."""
    w, extra = refined(workload, level)
    if extra:
        w["dt_scale"] = extra[-1]
    return w


def collect_level(build, workload, directory, device):
    extra = ("--save-q",) if workload["application"] == "fletcher" else ()
    cmd = C.command(build, workload, C.REFERENCE, directory, directory.name, device, "validate", 0, extra=extra)
    execution = C.run_process(cmd, directory, None, C.run_env())
    C.write_json(directory / "execution.json", execution)
    if execution["exit_code"] != 0:
        raise ValueError(f"{directory}: execução FP64 falhou, consulte stderr.txt")
    result = C.load_json(directory / "result.json")
    config = result["config"]
    dt = (result.get("params") or config)["dt"]
    contract = config["numerical_contract"]
    if contract.get("version") != 2 or config["precision"] != C.REFERENCE:
        raise ValueError(f"{directory}: esperado FP64 com contrato numérico 2")
    if workload["application"] == "hotspot3d" and result["params"]["cc"] < 0:
        raise ValueError(f"{directory}: coeficiente central negativo na referência térmica")
    states = {}
    for field in FIELDS[workload["application"]]:
        path = directory / ("final_state_q.bin" if field == "q" else "final_state.bin")
        descriptor = C.state_descriptor(path)
        if (descriptor["dtype"] != "f64" or "scale" in descriptor or descriptor["endianness"] != "little"
                or descriptor["step"] != config["steps"]):
            raise ValueError(f"{path}: esperado estado FP64 sem codificação")
        states[field] = {"path": str(path), "sha256": C.sha256(path), "descriptor": descriptor}
    return {
        "workload": workload, "dt": dt, "steps": config["steps"], "contract": contract,
        "states": states, "input_sha256": {
            key: C.sha256(Path(C.ROOT) / workload[key]) for key in ("temp_file", "power_file") if workload.get(key)
        },
    }


def restrict_horizontal(state, base, factor, target):
    """Seleciona centros coincidentes em x e y, mantendo z. O arquivo é x-contíguo."""
    fine = state["descriptor"]
    nx, ny, nz = (base[k] for k in ("nx", "ny", "nz"))
    if factor < 1 or factor % 2 != 1 or (fine["nx"], fine["ny"], fine["nz"]) != (nx * factor, ny * factor, nz):
        raise ValueError("malhas térmicas incompatíveis para selecionar centros coincidentes")
    row_bytes = fine["nx"] * 8
    offset = factor // 2
    with open(state["path"], "rb") as src, target.open("wb") as dst:
        for k in range(nz):
            for j in range(ny):
                src.seek((k * fine["ny"] + j * factor + offset) * row_bytes)
                row = array("d")
                row.fromfile(src, fine["nx"])
                row[offset::factor].tofile(dst)
    C.write_json(target.with_suffix(".json"), dict(fine, nx=nx, ny=ny, nz=nz))
    return str(target)


def compare_levels(build, directory, application, field, time, space):
    paths = {f"t{i}": (item["states"][field]["path"], 4**i if application == "fletcher" else 1)
             for i, item in enumerate(time)}
    pairs = list(combinations(paths, 2))
    if space:
        base = time[0]["states"][field]["descriptor"]
        for i, item in enumerate(space, 1):
            path = directory / f"{field}-spatial-{i}.bin"
            paths[f"s{i}"] = (restrict_horizontal(item["states"][field], base, HOTSPOT_RATIO**i, path), 1)
        pairs += list(combinations(("t2", "s1", "s2"), 2)) + [("t0", "s1"), ("t1", "s1")]
    suffix = "_interior" if application == "fletcher" else ""
    comparisons = {}
    for coarse, fine in pairs:
        candidate, cand_scale = paths[coarse]
        reference, ref_scale = paths[fine]
        out = directory / f"{field}-{coarse}-{fine}.json"
        m = C.compare_states(build, reference, candidate, out,
                             ref_scale if ref_scale != 1 else None,
                             candidate_scale=cand_scale if cand_scale != 1 else None)
        if m.get("error"):
            raise ValueError(f"{out}: {m['error']}")
        count = m[f"n_compared{suffix}"]
        norm = m[f"reference_l2_norm{suffix}"]
        comparisons[coarse + fine] = {
            "rmse": m[f"rmse{suffix}"],
            "reference_rms": norm / math.sqrt(count) if count and norm is not None else None,
            "cells": count, "nonfinite": m["nonfinite_reference"] + m["nonfinite_candidate"],
            "source": out.name,
        }
    return comparisons


def collect_workload(build, workload, directory, device, pilot=False):
    time = [collect_level(build, temporal_workload(workload, i), directory / f"time-{i}", device)
            for i in range(3)]
    dt, steps = time[0]["dt"], time[0]["steps"]
    for i, item in enumerate(time):
        if item["dt"] * 2**i != dt or item["steps"] != steps * 2**i or item["contract"] != time[0]["contract"]:
            raise ValueError(f"{directory}: passo, instante final ou contrato incompatível na série temporal")
    space = []
    if pilot:
        for i in (1, 2):
            refined_grid = hotspot_pilot(directory / f"inputs-space-{i}", HOTSPOT_RATIO**i)
            item = collect_level(build, temporal_workload(refined_grid, 2), directory / f"space-{i}", device)
            if any(item[key] != time[2][key] for key in ("dt", "steps", "contract")):
                raise ValueError(f"{directory}: instante final ou contrato incompatível na série espacial")
            space.append(item)
    app = workload["application"]
    return {
        "application": app, "workload_id": workload["workload_id"], "time": time, "space": space,
        "time_ratio": 2, "space_ratio": HOTSPOT_RATIO if pilot else None,
        "space_scope": "horizontal_fixed_layers" if pilot else None,
        "fields": {field: compare_levels(build, directory, app, field, time, space) for field in FIELDS[app]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--workload-id", action="append", default=[])
    parser.add_argument("--workloads", action="append")
    parser.add_argument("--hotspot-pilot", action="store_true")
    parser.add_argument("--device", default="0")
    parser.add_argument("--output-root", default=Path(C.RAW_ROOT), type=Path)
    parser.add_argument("--campaign-id")
    args = parser.parse_args()
    if not args.workload_id and not args.hotspot_pilot:
        parser.error("indique --workload-id ou --hotspot-pilot")
    if sys.byteorder != "little":
        parser.error("estados de refinamento exigem little-endian")
    catalog = C.load_workloads(args.workloads or C.workload_catalogs())
    if unknown := sorted(set(args.workload_id) - catalog.keys()):
        parser.error(f"workloads desconhecidos: {unknown}")
    workloads = [catalog[wid] for wid in sorted(set(args.workload_id))]
    if args.hotspot_pilot and HOTSPOT_PILOT in args.workload_id:
        parser.error("o piloto já foi incluído pelo catálogo")
    build = args.build_dir.resolve()
    campaign = args.output_root.resolve() / (args.campaign_id or C.raw_id("refinement"))
    campaign.mkdir(parents=True)
    if args.hotspot_pilot:
        workloads.append(hotspot_pilot(campaign / HOTSPOT_PILOT / "inputs", 1))
    applications = sorted({w["application"] for w in workloads})
    record = {
        "schema": SCHEMA, "created_utc": C.utcnow(), "git": C.git_state(), "build": C.build_git_info(build),
        "environment": C.environment_identity(), "device_uuid": C.device_uuid(args.device), "argv": sys.argv,
        "binary_sha256": {app: C.sha256(C.executable(build, app, C.REFERENCE)) for app in applications},
        "workloads": [], "failures": [],
    }
    C.collect_environment(campaign / "environment", build)
    for workload in workloads:
        wid = workload["workload_id"]
        try:
            record["workloads"].append(collect_workload(build, workload, campaign / wid, args.device,
                                                        wid == HOTSPOT_PILOT and args.hotspot_pilot))
        except (OSError, ValueError) as error:
            record["failures"].append({"workload_id": wid, "error": str(error)})
            print(f"{wid}: {error}", file=sys.stderr)
        C.write_json(campaign / "refinement.json", record)
    files = sorted(path for path in campaign.rglob("*") if path.is_file())
    with (campaign / "MANIFEST.sha256").open("x") as manifest:
        for path in files:
            manifest.write(f"{C.sha256(path)}  {path.relative_to(campaign)}\n")
    print(campaign)
    return int(bool(record["failures"]))


if __name__ == "__main__":
    sys.exit(main())
