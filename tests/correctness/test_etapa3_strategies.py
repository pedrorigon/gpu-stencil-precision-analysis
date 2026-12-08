"""Etapa 3: contratos das estratégias novas de cálculo reduzido, emulação e TF32, nas duas aplicações.

HotSpot3D (binário sem contração de FMA, malha com ladrilhos parciais):
  - estado finito, contrato numérico com cálculo reduzido declarado e CPU = GPU bit a bit fora dos Tensor Cores;
  - controles exatos: fp32dc = exmyd sem opções (E8M23), emue5m10 = fp16c e emue8m7 = bf16c, bit a bit;
  - palavra dupla a menos de 1e-9 K do FP64; TF32 e 3xTF32 com erro no nível do estado FP32;
  - mais bits na aritmética emulada, menos erro; SR com sementes iguais repete e com sementes diferentes muda;
  - CUDA Graph igual ao laço sem grafo.
Fletcher (malha pequena do test_precision_v2):
  - estado finito e contrato; 3xTF32 com erro de FP32 e menor que o do TF32; ordem do erro na expansão BF16;
  - mais bits na aritmética emulada, menos erro; estado FP32 com tendência em 16 bits não pior que o fp16nd.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes

t = Test("test_etapa3_strategies")
GRID = ["--nx", 19, "--ny", 17, "--nz", 7, "--steps", 13]


def hotspot(tag, precision, *extra, exe="hotspot3d_nofma"):
    return t.hotspot(tag, "--precision", precision, *GRID, *extra, exe=exe)


def final(r):
    return os.path.join(r["_dir"], "final_state.bin")


ref = hotspot("h-fp64", "fp64")
NEW_SCALAR = ["fp32dc", "fp16wsr", "bf16wsr", "fp16t32", "bf16t32", "dw32", "emue5m10", "emue8m7", "emue6m9", "emue8m10",
              "emue8m13", "emue8m16", "emue8m19", "emufp16sr", "emubf16sr", "emup16"]
errors = {}
for p in NEW_SCALAR + ["tctf32", "tctf32x3"]:
    r = hotspot("h-" + p, p, *([] if p.startswith("tc") else ["--cpu-check"]), "--rounding-seed", 7)
    nc = r["config"]["numerical_contract"]
    t.check(r["output"]["nonfinite_count"] == 0, f"hotspot {p}: estado finito")
    # Os codecs em FP32 (fp32dc, como o fp32d) declaram storage_only_reduction pela regra do contrato (cálculo FP32).
    t.check(nc["version"] == 2 and (p == "fp32dc" or not nc["storage_only_reduction"]), f"hotspot {p}: contrato numérico")
    if not p.startswith("tc"):
        t.check(r["cpu_check"]["bitwise_equal"], f"hotspot {p}: CPU = GPU bit a bit")
    e = t.compare(final(ref), "f64", final(r), r["output"]["dtype"])
    errors[p] = e["max_abs_error"]
    print(p, "erro máximo (K):", e["max_abs_error"], "contrato:", nc["operand_precision"], "|", nc["backend"], flush=True)

ex = hotspot("h-exmyd", "exmyd")
t.check(same_bytes(final(ex), final({"_dir": os.path.join(t.out, "h-fp32dc")})), "hotspot fp32dc = exmyd (E8M23) bit a bit")
for emulated, native in (("emue5m10", "fp16c"), ("emue8m7", "bf16c")):
    n = hotspot("h-" + native, native)
    t.check(same_bytes(final(n), os.path.join(t.out, "h-" + emulated, "final_state.bin")),
            f"hotspot {emulated} (emulado) = {native} (nativo) bit a bit")
t.check(errors["dw32"] < 1e-9, "hotspot dw32: a menos de 1e-9 K do FP64")
# Com 13 passos, o erro máximo do TF32 e do 3xTF32 no HotSpot3D é dominado pelo estado FP32 centrado (os pesos são exatos);
# a diferença entre os dois aparece no Fletcher, abaixo.
t.check(errors["tctf32x3"] < 1e-3 and errors["tctf32"] < 1e-3, "hotspot tctf32 e tctf32x3: erro no nível do estado FP32")
t.check(errors["emue8m19"] < errors["emue8m13"] < errors["emue8m10"], "hotspot: E8M19 < E8M13 < E8M10 no erro")
for p in ("emufp16sr", "fp16wsr"):
    a = hotspot(f"h-{p}-s1", p, "--rounding-seed", 7)
    b = hotspot(f"h-{p}-s2", p, "--rounding-seed", 8)
    t.check(same_bytes(final(a), os.path.join(t.out, "h-" + p, "final_state.bin")), f"hotspot {p}: mesma semente, mesmos bits")
    t.check(not same_bytes(final(a), final(b)), f"hotspot {p}: sementes diferentes, estados diferentes")
for p in ("fp16t32", "emue8m10", "dw32", "tctf32", "emufp16sr"):
    c = hotspot(f"h-ctl-{p}", p, "--rounding-seed", 7, exe="hotspot3d")
    g = hotspot(f"h-graph-{p}", p, "--rounding-seed", 7, "--cuda-graph", exe="hotspot3d")
    t.check(same_bytes(final(c), final(g)), f"hotspot {p}: CUDA Graph igual ao laço")

# ---------------- Fletcher ----------------
def fletcher(p, tag=None, extra=()):
    out = os.path.join(t.out, tag or "f-" + p)
    binary = "fletcher" if p == "fp32" else "fletcher_" + p
    t.run([t.exe(binary + "/fletcher_CUDA"), "TTI", 24, 20, 18, 4, 12.5, 12.5, 12.5, .001, .08, 32, 8, "--output-dir", out,
           "--mode", "validate", "--save-q", "--nvml-interval-ms", 0, *extra])
    r = json.load(open(out + "/result.json"))
    r["_dir"] = out
    return r


fref = fletcher("fp64")
ferr = {}
for p in ("fp16nd", "bf16nd", "fp16t32", "bf16t32", "emue5m10", "emue8m7", "emue6m9", "emue8m10", "emue8m13", "emue8m16",
          "emue8m19", "emup16", "tctf32", "tctf32x3", "tcbf16x3", "tcbf16x6", "tcbf16x9"):
    a = fletcher(p)
    e = t.compare(fref["_dir"] + "/final_state.bin", "f64", a["_dir"] + "/final_state.bin", a["output"]["dtype"])
    nc = a["config"]["numerical_contract"]
    t.check(e["nonfinite_candidate"] == 0 and nc["version"] == 2, f"fletcher {p}: estado finito e contrato")
    ferr[p] = e["relative_l2_error"]
    print(p, "L2 relativo:", e["relative_l2_error"], "contrato:", nc["operand_precision"], "|", nc["backend"], flush=True)
t.check(ferr["tctf32x3"] < .002 and ferr["tctf32x3"] < ferr["tctf32"], "fletcher tctf32x3: erro no nível do FP32 e menor que o do TF32")
t.check(ferr["tcbf16x3"] >= ferr["tcbf16x6"] >= ferr["tcbf16x9"] * 0.999, "fletcher: erro do BF16 x3 >= x6 >= x9")
t.check(ferr["emue8m19"] < ferr["emue8m13"] < ferr["emue8m10"], "fletcher: E8M19 < E8M13 < E8M10 no erro")
t.check(ferr["fp16t32"] <= ferr["fp16nd"] * 1.05, "fletcher fp16t32: estado FP32 não pior que o fp16nd")
for emulated, native in (("emue5m10", "fp16nd"), ("emue8m7", "bf16nd")):
    print(f"{emulated} x {native}: L2 {ferr[emulated]} x {ferr[native]}", flush=True)
for p in ("tctf32", "fp16t32", "emue8m10"):
    a = fletcher(p, "graph-control-" + p, extra=("--rounding-seed", 99))
    g = fletcher(p, "graph-" + p, extra=("--rounding-seed", 99, "--cuda-graph"))
    t.check(all(same_bytes(a["_dir"] + "/" + f, g["_dir"] + "/" + f) for f in ("final_state.bin", "final_state_q.bin")),
            f"fletcher {p}: CUDA Graph igual ao laço")
t.finish()
