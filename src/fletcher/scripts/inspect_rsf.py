#!/usr/bin/env python3
"""
Inspects one or two .rsf@ files (raw float32) and prints per-timestep
statistics, values at key points (the source and its neighbors) and the count
of exact zeros. Useful for isolating divergence between backends without
instrumenting the code.

Usage:
    ./inspect_rsf.py SX SY SZ NT FILE [FILE2]
    ./inspect_rsf.py 284 284 284 50 TTI_CUDA_*.rsf@ TTI_HIP_*.rsf@

Shows every timestep by default; use --max-it N to limit.
"""

import argparse
import numpy as np
import sys


def stats(arr, label):
    nz = int(np.count_nonzero(arr == 0.0))
    nonzero = arr[arr != 0.0]
    return (
        f"{label}: "
        f"min={float(arr.min()):+.3e} max={float(arr.max()):+.3e} "
        f"|max|={float(np.abs(arr).max()):.3e} "
        f"mean|.|={float(np.abs(arr).mean()):.3e} "
        f"zeros={nz}/{arr.size} ({100.0*nz/arr.size:.1f}%)"
    )


def probe(arr, sx, sy, label):
    sz = arr.shape[0]
    iz = sz // 2
    iy = sy // 2
    ix = sx // 2
    pts = [
        (ix,     iy,     iz,     "source"),
        (ix + 1, iy,     iz,     "src+1x"),
        (ix,     iy + 1, iz,     "src+1y"),
        (ix,     iy,     iz + 1, "src+1z"),
        (ix + 4, iy + 4, iz,     "src+4xy"),
        (ix,     iy,     iz + 8, "src+8z"),
    ]
    line = f"{label} probe: "
    parts = []
    for (px, py, pz, name) in pts:
        v = float(arr[pz, py, px])
        parts.append(f"{name}({px},{py},{pz})={v:+.3e}")
    return line + " ".join(parts)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("sx", type=int)
    p.add_argument("sy", type=int)
    p.add_argument("sz", type=int)
    p.add_argument("nt", type=int)
    p.add_argument("file1")
    p.add_argument("file2", nargs="?", default=None)
    p.add_argument("--max-it", type=int, default=None,
                   help="limite de timesteps a imprimir")
    args = p.parse_args()

    n_iter = args.nt if args.max_it is None else min(args.nt, args.max_it)
    voxels = args.sx * args.sy * args.sz
    snap_bytes = voxels * 4

    f1 = open(args.file1, "rb")
    f2 = open(args.file2, "rb") if args.file2 else None

    try:
        for it in range(n_iter):
            raw1 = f1.read(snap_bytes)
            if len(raw1) != snap_bytes:
                print(f"it={it}: leitura incompleta de {args.file1}")
                break
            a = np.frombuffer(raw1, dtype=np.float32).reshape(args.sz, args.sy, args.sx)

            print(f"\n=== it={it} ===")
            print(f"  {stats(a, 'A')}")
            print(f"  {probe(a, args.sx, args.sy, 'A')}")

            if f2 is not None:
                raw2 = f2.read(snap_bytes)
                if len(raw2) != snap_bytes:
                    print(f"it={it}: leitura incompleta de {args.file2}")
                    break
                b = np.frombuffer(raw2, dtype=np.float32).reshape(args.sz, args.sy, args.sx)
                print(f"  {stats(b, 'B')}")
                print(f"  {probe(b, args.sx, args.sy, 'B')}")

                diff = a - b
                eq = int(np.count_nonzero(diff == 0.0))
                print(f"  DIFF: |max|={float(np.abs(diff).max()):.3e} "
                      f"mean|.|={float(np.abs(diff).mean()):.3e} "
                      f"identical={eq}/{voxels} ({100.0*eq/voxels:.1f}%)")
    finally:
        f1.close()
        if f2 is not None:
            f2.close()


if __name__ == "__main__":
    main()
