#!/usr/bin/env python3
"""Coleta FP64 da DEC-050, fora das regiões cronometradas das campanhas.

As cargas existentes admitem a série temporal. O piloto térmico usa a mesma
função inicial no plano em três malhas com centros coincidentes e camadas fixas.
Os estados, descritores, hashes, comparações e comandos ficam na pasta da coleta.
"""
from array import array
from itertools import combinations
import math
from pathlib import Path
import struct
import sys

import common as C


SCHEMA = "stencil_refinement/1"
FIELDS = {"fletcher": ("p", "q"), "hotspot3d": ("temperature",)}
HOTSPOT_PILOT = "hs3d-horizontal-24x24x4-s5000"
HOTSPOT_RATIO = 3
# Níveis da série temporal. A DEC-082 acrescenta dt/8 fora do piloto espacial, para testar o modelo de dois termos do
# Fletcher, cuja fonte entra um passo à frente.
TEMPORAL_LEVELS = (3, 4)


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
    """Reduz dt por potências de dois e mantém o instante final."""
    if workload["application"] == "hotspot3d":
        base = float(workload.get("dt_scale") or 1.0)
        return dict(workload, steps=int(workload["steps"]) << level, dt_scale=repr(base * 0.5**level))
    dt = struct.unpack("<f", struct.pack("<f", float(workload["dt"])))[0]
    return dict(workload, dt=repr(dt * 0.5**level))


def collect_level(build, workload, directory, device, *, timeout=1800, cpus=None, host_memory=None):
    extra = ("--save-q",) if workload["application"] == "fletcher" else ()
    cmd = C.command(build, workload, C.REFERENCE, directory, directory.name, device, "validate", 0, host_memory=host_memory, extra=extra)
    execution = C.run_process(cmd, directory, timeout, C.run_env(), cpus)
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


def collect_workload(build, workload, directory, device, pilot=False, levels=3, **execution):
    if sys.byteorder != "little":
        raise ValueError("estados de refinamento exigem little-endian")
    if levels not in TEMPORAL_LEVELS or pilot and levels != 3:
        raise ValueError("a série temporal tem três níveis, ou quatro fora do piloto espacial (DEC-082)")
    time = [collect_level(build, temporal_workload(workload, i), directory / f"time-{i}", device, **execution)
            for i in range(levels)]
    dt, steps = time[0]["dt"], time[0]["steps"]
    for i, item in enumerate(time):
        if item["dt"] * 2**i != dt or item["steps"] != steps * 2**i or item["contract"] != time[0]["contract"]:
            raise ValueError(f"{directory}: passo, instante final ou contrato incompatível na série temporal")
    space = []
    if pilot:
        for i in (1, 2):
            refined_grid = hotspot_pilot(directory / f"inputs-space-{i}", HOTSPOT_RATIO**i)
            item = collect_level(build, temporal_workload(refined_grid, 2), directory / f"space-{i}", device, **execution)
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
