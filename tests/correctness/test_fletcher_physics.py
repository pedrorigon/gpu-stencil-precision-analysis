"""Validação física do Fletcher adaptado (docs/05 §5.2; DEC-019), no modo instrumentado:

1. Centrossimetria: num meio homogêneo, com a fonte pontual em c, o operador TTI discreto (derivadas segundas e
   cruzadas) é invariante por inversão r -> -r; antes de a frente de onda atingir a zona de absorção, p(c+d) e
   p(c-d) coincidem até o arredondamento. Em FP64: diferença máxima <= 1e-10 do maior |p| (as somas das derivadas
   cruzadas mudam de ordem entre pontos simétricos, o que só muda o arredondamento).
2. Velocidades: o atraso entre dois receptores na mesma direção, estimado por correlação cruzada com interpolação
   parabólica, dá a velocidade de propagação. Meio isotrópico (eps = delta = 0): v = vp em x e z. Meio VTI (eixo de
   simetria vertical, theta = 0, eps = 0,24, delta = 0,1): v = vp ao longo do eixo (z) e vp*sqrt(1 + 2 eps) na
   horizontal (x), como em v2px = v2pz (1 + 2 eps) do modelo. Tolerância de 3%: dispersão numérica do esquema
   (2ª ordem no tempo, 8ª no espaço) para as frequências dominantes da fonte de 40 Hz e resolução da estimativa.
3. Estratégias reduzidas (FP16/BF16 no armazenamento, BF16 em tudo) produzem campos finitos.
"""
import csv
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test  # noqa: E402

t = Test("test_fletcher_physics")
BORD = 4


def run(build, tag, n, absorb, tmax, receivers, medium=None, extra=()):
    out = os.path.join(t.out, tag)
    cmd = [os.path.join(t.build, build, "fletcher_CUDA"), "TTI", n, n, n, absorb, 12.5, 12.5, 12.5, 0.001, tmax, 32, 8,
           "--output-dir", out, "--mode", "validate", "--nvml-interval-ms", 0, "--no-save-final",
           "--receivers", ";".join(f"{x},{y},{z}" for x, y, z in receivers), *extra]
    if medium:
        cmd += ["--medium", ",".join(str(v) for v in medium)]
    t.run(cmd)
    with open(os.path.join(out, "receivers.csv")) as f:
        rows = list(csv.reader(f))
    traces = [[float(r[k]) for r in rows[1:]] for k in range(2, len(rows[0]))]
    with open(os.path.join(out, "result.json")) as f:
        return traces, json.load(f)


def delay_steps(a, b, max_lag):
    """Atraso (em passos) de b em relação a a: máximo da correlação cruzada, com interpolação parabólica."""
    def corr(lag):
        return sum(a[i] * b[i + lag] for i in range(len(a) - lag))
    c = [corr(lag) for lag in range(max_lag + 1)]
    k = max(range(1, max_lag), key=lambda i: c[i])
    den = c[k - 1] - 2 * c[k] + c[k + 1]
    return k + (0.5 * (c[k - 1] - c[k + 1]) / den if den != 0 else 0.0)


# 1. Centrossimetria (FP64), malha 48^3 + absorção 8: fonte em c = 36; zona de absorção a 24 células; 60 passos
c = (48 + 2 * BORD + 2 * 8) // 2
offsets = [(5, 0, 0), (0, 6, 0), (0, 0, 7), (3, -4, 2), (-2, 5, -3)]
points = []
for d in offsets:
    points += [tuple(c + v for v in d), tuple(c - v for v in d)]
tr, res = run("fletcher_fp64", "symmetry-fp64", 48, 8, 0.06, points)
peak = max(abs(v) for trace in tr for v in trace)
asym = max(abs(x - y) for k in range(0, len(tr), 2) for x, y in zip(tr[k], tr[k + 1]))
t.check(res["config"]["precision_compute"] == "fp64" and peak > 0 and asym <= 1e-10 * peak,
        f"FP64: centrossimetria em torno da fonte, |p(c+d) - p(c-d)| <= 1e-10 max|p| (obtido {asym / peak:.2e})")

# 2. Velocidades, malha 96^3 + absorção 16: fonte em 68; receptores a 10 e 30 células em +x e +z
n, absorb = 96, 16
c = (n + 2 * BORD + 2 * absorb) // 2
rx = [(c + 10, c, c), (c + 30, c, c)]
rz = [(c, c, c + 10), (c, c, c + 30)]
dist = 20 * 12.5  # metros entre os receptores de cada par
for name, medium, vx, vz in (("isotrópico", (3000, 0, 0, 0, 0), 3000.0, 3000.0),
                             ("VTI", (3000, 0.24, 0.1, 0, 0), 3000.0 * math.sqrt(1 + 2 * 0.24), 3000.0)):
    tr, res = run("fletcher", f"velocity-{name}", n, absorb, 0.25, rx + rz, medium)
    for axis, (a, b), expected in (("x", (tr[0], tr[1]), vx), ("z", (tr[2], tr[3]), vz)):
        v = dist / (delay_steps(a, b, 150) * 0.001)
        t.check(abs(v - expected) <= 0.03 * expected,
                f"meio {name}, eixo {axis}: velocidade {v:.0f} m/s, esperado {expected:.0f} m/s (tolerância 3%)")

# 3. Estratégias reduzidas: campos finitos e não nulos
for build in ("fletcher_fp16s", "fletcher_bf16s", "fletcher_bf16", "fletcher_fp32mbf16", "fletcher_fp16smbf16",
              "fletcher_bf16smbf16", "fletcher_fp16ssr", "fletcher_bf16ssr", "fletcher_fp8e5m2s"):
    tr, res = run(build, f"finite-{build}", 48, 8, 0.1, [(36, 36, 36), (40, 36, 36)])
    finite = all(math.isfinite(v) for trace in tr for v in trace)
    t.check(finite and max(abs(v) for v in tr[0]) > 0,
            f"{res['config']['precision']}: campo finito e não nulo (armazenamento {res['config']['precision_storage']})")
t.finish()
