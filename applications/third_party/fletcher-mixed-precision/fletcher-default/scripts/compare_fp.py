#!/usr/bin/env python3
"""
Floating-point tolerant comparison of two .rsf@ files (raw float32).

Python equivalent of the C comparator: for each timestep it keeps a running
maxval (the largest |reference| seen up to that plane) and counts elements
where |a-b| > maxval * MAX_ERROR.

Usage:
    ./compare_fp.py n1 n2 n3 n4 reference candidate [--output-diff out.bin]
                    [--max-error 1e-1]

n1..n4 match the C comparator: plane dimensions (n1*n2), planes per timestep
(n3), and number of timesteps (n4).
"""

import argparse
import numpy as np
import sys

EPS = 1.0e-15
DEFAULT_MAX_ERROR = 1.0e-1


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("n1", type=int)
    p.add_argument("n2", type=int)
    p.add_argument("n3", type=int)
    p.add_argument("n4", type=int)
    p.add_argument("reference")
    p.add_argument("candidate")
    p.add_argument("--output-diff", default=None,
                   help="optional file to write the difference volume to")
    p.add_argument("--max-error", type=float, default=DEFAULT_MAX_ERROR,
                   help=f"relative tolerance (default {DEFAULT_MAX_ERROR})")
    p.add_argument("--top-errors", type=int, default=0,
                   help="print the N largest diffs with (x,y) coordinates per failing plane")
    args = p.parse_args()

    plane_count = args.n1 * args.n2
    plane_bytes = plane_count * 4  # float32

    print(f"n1={args.n1} n2={args.n2} n3={args.n3} n4={args.n4}")
    print(f"reference: {args.reference}")
    print(f"candidate: {args.candidate}")
    print(f"max_error: {args.max_error}")

    f3 = open(args.output_diff, "wb") if args.output_diff else None
    global_errors = 0

    try:
        with open(args.reference, "rb") as f1, open(args.candidate, "rb") as f2:
            for it in range(args.n4):
                maxval = EPS
                for iz in range(args.n3):
                    raw1 = f1.read(plane_bytes)
                    raw2 = f2.read(plane_bytes)
                    if len(raw1) != plane_bytes or len(raw2) != plane_bytes:
                        sys.exit(f"error: incomplete read at it={it} iz={iz}")
                    a = np.frombuffer(raw1, dtype=np.float32)
                    b = np.frombuffer(raw2, dtype=np.float32)

                    pmax = float(np.abs(a).max())
                    if pmax > maxval:
                        maxval = pmax

                    diff = a - b
                    threshold = maxval * args.max_error
                    plane_errors = int(np.count_nonzero(np.abs(diff) > threshold))
                    global_errors += plane_errors

                    if plane_errors:
                        abs_diff = np.abs(diff)
                        max_abs_diff = float(abs_diff.max())
                        print(f"{plane_errors} errors in plane it={it} iz={iz} "
                              f"maxval={maxval:.6f} max|diff|={max_abs_diff:.6e}")
                        if args.top_errors > 0:
                            n = min(args.top_errors, plane_errors)
                            top_idx = np.argpartition(abs_diff, -n)[-n:]
                            top_idx = top_idx[np.argsort(-abs_diff[top_idx])]
                            for k in top_idx:
                                ix = int(k) % args.n1
                                iy = int(k) // args.n1
                                print(f"    (x={ix:4d}, y={iy:4d}) "
                                      f"ref={float(a[k]):+.6e} "
                                      f"cand={float(b[k]):+.6e} "
                                      f"diff={float(diff[k]):+.6e}")

                    if f3 is not None:
                        f3.write(diff.tobytes())
                print(f"it={it} maxval={maxval:.6f}")
    finally:
        if f3 is not None:
            f3.close()

    if global_errors:
        print(f"FAIL: {global_errors} elements outside the tolerance")
        sys.exit(1)
    print("success")
    sys.exit(0)


if __name__ == "__main__":
    main()
