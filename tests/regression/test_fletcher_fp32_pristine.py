"""Regressão do Fletcher: com a política Fp32, applications/fletcher/ (cópia editável) produz o mesmo campo de onda,
byte a byte, que a cópia intocada de applications/third_party/ (fletcher-default no commit fixado), em malhas múltiplas e
não múltiplas do bloco. Confere também determinismo, número de passos, coerência do .rsf@ com o cabeçalho
.rsf e que o último instantâneo é finito e não nulo.
Se a política ativa de applications/fletcher/include/precision.hpp deixar de ser Fp32, a igualdade não se aplica.
"""
import math
import os
import struct
import sys
from array import array

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes  # noqa: E402

t = Test("test_fletcher_fp32_pristine")
SRC = os.path.join(t.build, "fletcher", "fletcher_CUDA")
PRISTINE = os.path.join(t.build, "fletcher_pristine", "fletcher_CUDA")
BORD = 4                  # halo do estêncil de 8ª ordem (BORD em src/main.cpp)
H, DT, TMAX = 12.5, 0.001, 0.1   # 100 passos: a ondícula de 40 Hz tem pico em ~0,089 s
# (nx, ny, nz, absorção, bloco x, bloco y)
CASES = [(48, 48, 48, 8, 32, 8), (48, 48, 48, 8, 32, 16), (48, 48, 48, 8, 16, 16), (48, 48, 48, 8, 64, 8),
         (37, 29, 23, 4, 32, 8), (37, 29, 23, 4, 24, 4)]


def f32(x):
    return struct.unpack("f", struct.pack("f", x))[0]


def run(exe, outdir, case):
    nx, ny, nz, absorb, bx, by = case
    os.makedirs(outdir)
    # "1 1": BLOCK_Z (não usado pelo kernel) e WRITE_DATA
    p = t.run([exe, "TTI", nx, ny, nz, absorb, H, H, H, DT, TMAX, bx, by, 1, 1], cwd=outdir)
    lines = p.stdout.splitlines()
    i = lines.index("backend,nx,ny,nz,dt,st,t_loop_total,t_propagate,GSamples")
    csv = dict(zip(lines[i].split(","), lines[i + 1].split(",")))
    return csv, os.path.join(outdir, "TTI.rsf@"), os.path.join(outdir, "TTI.rsf")


def header(path):
    with open(path) as f:
        return dict(line.strip().split("=", 1) for line in f if "=" in line)


steps = math.ceil(f32(f32(TMAX) / f32(DT)))   # st = ceil(tmax/dt) em float, como em src/main.cpp
for k, case in enumerate(CASES):
    nx, ny, nz, absorb, bx, by = case
    tag = f"{nx}x{ny}x{nz}-a{absorb}-b{bx}x{by}"
    _, ref_bin, ref_hdr = run(PRISTINE, os.path.join(t.out, tag, "pristine"), case)
    csv, cand_bin, cand_hdr = run(SRC, os.path.join(t.out, tag, "src"), case)
    t.check(same_bytes(ref_bin, cand_bin),
            f"{tag}: campo de onda .rsf@ idêntico ao fletcher-default intocado (política ativa deve ser Fp32)")
    t.check(same_bytes(ref_hdr, cand_hdr), f"{tag}: cabeçalho .rsf idêntico")
    t.check(csv["backend"] == "CUDA" and int(csv["st"]) == steps, f"{tag}: {csv['st']} passos (esperado {steps})")

    sx, sy, sz = (n + 2 * BORD + 2 * absorb for n in (nx, ny, nz))
    h = header(cand_hdr)
    nsnap = int(h.get("n4", 0))
    cells = sx * sy * sz
    t.check(nsnap > 0 and [int(h[d]) for d in ("n1", "n2", "n3")] == [sx, sy, sz]
            and os.path.getsize(cand_bin) == nsnap * cells * 4,
            f"{tag}: .rsf@ com {nsnap} instantâneos de {sx}x{sy}x{sz} float32, coerente com o cabeçalho")
    last = array("f")
    with open(cand_bin, "rb") as f:
        f.seek((nsnap - 1) * cells * 4)
        last.frombytes(f.read())
    peak = max(abs(v) for v in last)
    t.check(all(math.isfinite(v) for v in last) and peak > 0,
            f"{tag}: último instantâneo finito e não nulo (max|p| = {peak:.3e})")

    if k == 0:
        _, again, _ = run(SRC, os.path.join(t.out, tag, "src-repeat"), case)
        t.check(same_bytes(cand_bin, again), f"{tag}: execução repetida idêntica (determinismo)")
        os.remove(again)
    os.remove(ref_bin)
    os.remove(cand_bin)
t.finish()
