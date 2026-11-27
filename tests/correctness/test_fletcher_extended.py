"""Políticas estendidas do Fletcher (DEC-028): formatos de 4 a 8 bits e ponto fixo com escala estática, sorteio no
armazenamento e FP64 emulado por pares de FP32.

1. Escala: a amplitude medida na referência FP64, no ponto da fonte, cabe em kFieldAmplitude (lowbit_field.hpp).
2. Cada política: estado determinístico (duas execuções idênticas), aquecimento não altera o estado, sem variáveis na pilha
   do kernel e estado final gravado como FP32 ou FP64, comparável com a referência.
3. dw32: no nível do FP64 (L2 relativo muito abaixo do FP32), sem instrução FP64 no kernel (conferido no PTX, porque a
   imagem não traz o nvdisasm) e compilado sem contração de FMA.
4. q32: perto do FP32. Formatos de poucos bits: medidos, sem exigência de acurácia (podem falhar: é o que se quer saber).
"""
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import ROOT, Test, ptx_fp64_instructions, same_bytes  # noqa: E402

t = Test("test_fletcher_extended")
POLICIES = ("fp8e4m3z", "fp8e4m3zsr", "fp8e5m2z", "fp8e5m2zsr", "fp7e3m3z", "fp7e3m3zsr", "fp6e2m3z", "fp6e2m3zsr", "fp6e3m2z", "fp6e3m2zsr",
            "fp5e2m2z", "fp5e2m2zsr", "fp5e3m1z", "fp5e3m1zsr", "fp4e2m1z", "fp4e2m1zsr", "q32", "q16", "q16sr", "q12sr", "q8", "q8sr", "q6sr",
            "q5sr", "q4sr", "dw32", "fp8e4m3s", "fp8e5m2s", "fp32mbf16", "fp16smbf16", "bf16smbf16", "fp16ssr", "bf16ssr")
CASE = ["TTI", 48, 48, 48, 8, 12.5, 12.5, 12.5, 0.001, 0.2, 32, 8]


def run(build, tag, *extra):
    out = os.path.join(t.out, tag)
    t.run([os.path.join(t.build, build, "fletcher_CUDA"), *CASE, "--output-dir", out, "--nvml-interval-ms", 0, *extra])
    with open(os.path.join(out, "result.json")) as f:
        r = json.load(f)
    r["_dir"] = out
    return r


# 1. Amplitude na fonte (sx/2 em cada eixo), para o maior campo possível: tempo simulado maior que o pulso da fonte
s = 48 + 2 * (4 + 8)
out = os.path.join(t.out, "amplitude")
t.run([os.path.join(t.build, "fletcher_fp64", "fletcher_CUDA"), "TTI", 48, 48, 48, 8, 12.5, 12.5, 12.5, 0.001, 0.5, 32, 8,
       "--output-dir", out, "--nvml-interval-ms", 0, "--mode", "validate", "--receivers", f"{s // 2},{s // 2},{s // 2}"])
with open(os.path.join(out, "receivers.csv")) as f:
    peak = max(abs(float(row[2])) for row in list(csv.reader(f))[1:])
with open(os.path.join(ROOT, "applications", "fletcher", "include", "lowbit_field.hpp")) as f:
    amp = float(re.search(r"kFieldAmplitude = ([0-9.]+)", f.read()).group(1))
t.check(peak <= amp, f"amplitude medida na fonte: {peak:.3f} <= kFieldAmplitude ({amp})")

ref = run("fletcher_fp64", "ref")
ref_state = os.path.join(ref["_dir"], "final_state.bin")
fp32 = run("fletcher", "fp32")
err_fp32 = t.compare(ref_state, "f64", os.path.join(fp32["_dir"], "final_state.bin"), "f32")["relative_l2_error"]
errors = {}
for p in POLICIES:
    b = f"fletcher_{p}"
    a = run(b, f"a-{p}")
    c = run(b, f"b-{p}")
    w = run(b, f"w-{p}", "--warmup-ms", 20)
    fa = os.path.join(a["_dir"], "final_state.bin")
    t.check(same_bytes(fa, os.path.join(c["_dir"], "final_state.bin")) and same_bytes(fa, os.path.join(w["_dir"], "final_state.bin")),
            f"{p}: determinístico, e o aquecimento não altera o estado")
    t.check(a["config"]["precision"] == p and a["build"]["kernel_local_bytes"] == 0 and a["output"]["dtype"] in ("f32", "f64", "e4m3", "e5m2", "f16", "bf16"),
            f"{p}: identificação, pilha do kernel {a['build']['kernel_local_bytes']} B, estado {a['output']['dtype']}")
    errors[p] = t.compare(ref_state, "f64", fa, a["output"]["dtype"])
    print(f"     {p}: L2 relativo {errors[p]['relative_l2_error']}, não finitos {errors[p]['nonfinite_candidate']}", flush=True)

e_dw = errors["dw32"]["relative_l2_error"]
t.check(e_dw < 1e-3 * err_fp32, f"dw32 no nível do FP64: L2 relativo {e_dw:.3g} (FP32: {err_fp32:.3g})")
ops, found = ptx_fp64_instructions(
    t.device_ptx(os.path.join("applications", "fletcher", "backends", "cuda", "cuda_driver.cpp"), "-fmad=false", "-DUSE_CUDA",
                 "-DFLETCHER_PRECISION=Dw32", "-I" + os.path.join(ROOT, "applications", "fletcher", "backends", "cuda"),
                 "-I" + os.path.join(ROOT, "applications", "fletcher", "include"), "-I" + os.path.join(ROOT, "applications", "fletcher"),
                 "-I" + os.path.join(ROOT, "applications", "common")), "kernel_propagate")
t.check(found >= 1 and not ops, f"kernel do dw32 sem instrução FP64 no PTX ({len(ops)} em {found} entrada(s))")
built = run("fletcher_dw32", "dw32-build")
t.check(built["build"]["fmad"] is False, "dw32 compilado e registrado sem contração de FMA")
t.check(errors["q32"]["relative_l2_error"] < 100 * err_fp32 + 1e-3, f"q32 perto do FP32: {errors['q32']['relative_l2_error']:.3g}")
t.finish()
