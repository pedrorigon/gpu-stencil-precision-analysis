"""Decode current field samples and compare the sampled volume against FP64."""

import argparse
import csv
import json
import sys

from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "applications/integration"))
from evidence import matching_samples

DTYPES = {"f64": "<f8", "f32": "<f4", "f16": "<f2", "bf16": "<u2", "e4m3": "u1", "e5m2": "u1"}


def minifloats(values, exponent_bits, mantissa_bits, finite_only):
    max_exp = (1 << exponent_bits) - 1
    max_man = (1 << mantissa_bits) - 1
    bias = (1 << (exponent_bits - 1)) - 1
    exponent = ((values >> mantissa_bits) & max_exp).astype(int)
    mantissa = values & max_man
    absolute = np.where(exponent == 0, np.ldexp(mantissa.astype(float), 1 - bias - mantissa_bits),
                        np.ldexp(1 + mantissa / (1 << mantissa_bits), exponent - bias))
    if finite_only:
        absolute[(exponent == max_exp) & (mantissa == max_man)] = np.nan
    else:
        absolute[exponent == max_exp] = np.where(mantissa[exponent == max_exp] == 0, np.inf, np.nan)
    return np.copysign(absolute, np.where(values & 128, -1, 1))


def read_values(path, dtype):
    raw = np.fromfile(path, dtype=DTYPES[dtype])
    if dtype == "bf16":
        return (raw.astype("<u4") << 16).view("<f4")
    if dtype == "e4m3":
        return minifloats(raw, 4, 3, finite_only=True)
    if dtype == "e5m2":
        return minifloats(raw, 5, 2, finite_only=False)
    return raw


def split_samples(path, metadata):
    nx, ny, nz, mx, my, mz = (metadata[key] for key in ("nx", "ny", "nz", "mx", "my", "mz"))
    dtype = metadata["dtype"]
    count = nx * ny + nx * nz + ny * nz + mx * my * mz
    if path.stat().st_size != count * np.dtype(DTYPES[dtype]).itemsize:
        raise ValueError(f"Tamanho incompatível com o manifesto: {path}")
    a = read_values(path, dtype)
    i, j, k = nx * ny, nx * ny + nx * nz, nx * ny + nx * nz + ny * nz
    return {"xy": a[:i].reshape(ny, nx), "xz": a[i:j].reshape(nz, nx),
            "yz": a[j:k].reshape(nz, ny), "volume": a[k:].reshape(mz, my, mx)}


def compare_samples(reference, candidate):
    r = json.loads((reference / "manifest.json").read_text())
    c = json.loads((candidate / "manifest.json").read_text())
    if r["schema"] not in ("hotspot3d_field_samples/1", "fletcher_field_samples/1") or r["dtype"] != "f64":
        raise ValueError("Esperado um manifesto de amostras FP64")
    if not matching_samples(r, c):
        raise ValueError("Campo, coordenadas, malha ou instantes incompatíveis")
    rows = []
    for step in r["steps"]:
        name = f"step_{step:08d}.bin"
        ref = split_samples(reference / name, r)["volume"].astype(float)
        obs = split_samples(candidate / name, c)["volume"].astype(float)
        good = np.isfinite(ref) & np.isfinite(obs)
        error = np.abs(obs[good] - ref[good])
        quantiles = np.percentile(error, [1, 25, 50, 75, 99, 100]).tolist() if error.size else [None] * 6
        rows.append({"field": r["field"], "step": step, "time_s": step * r["dt"], "points": ref.size,
                     "compared": error.size, "nonfinite_reference": int(np.sum(~np.isfinite(ref))),
                     "nonfinite_candidate": int(np.sum(~np.isfinite(obs))),
                     "exact_fraction": float(np.mean(error == 0)) if error.size else None,
                     **dict(zip(("p01", "p25", "p50", "p75", "p99", "max"), quantiles))})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Diretório de amostras da referência")
    parser.add_argument("candidate", type=Path, help="Diretório de amostras da estratégia")
    parser.add_argument("--into", type=Path, required=True)
    args = parser.parse_args()
    rows = compare_samples(args.reference, args.candidate)
    with args.into.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
