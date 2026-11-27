"""Estratégias estendidas do HotSpot3D (DEC-028): formatos de 4 a 32 bits, forma de incremento, arredondamento
estocástico e esquema de Ozaki.

1. Cada estratégia: GPU idêntica bit a bit à referência CPU (build sem FMA), determinismo no build de produção, estado
   sem valores não finitos, nenhuma variável na pilha do kernel e bytes de memória coerentes.
2. Forma de incremento: é a mesma discretização. q32d e fp32d ficam perto do FP64 num caso curto.
3. Arredondamento estocástico: num caso em que o arredondamento ao mais próximo estagna, reduz o erro em relação ao
   FP64 nos formatos de 8 bits e em ponto fixo.
4. Esquema de Ozaki: erro relativo ao FP64 no nível do arredondamento acumulado, sem instrução FP64 no kernel.
5. Fonte com precisão correta: em ponto fixo a região invariante contém a solução (nada satura além dos extremos).
6. Malha que não cabe na memória: recusada antes de preparar a entrada, com status próprio.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import ROOT, Test, ptx_fp64_instructions, same_bytes  # noqa: E402

t = Test("test_hotspot3d_extended")
BYTES = {"fp32d": 4, "fp32dsr": 4, "fp16d": 2, "fp16dsr": 2, "bf16d": 2, "bf16dsr": 2, "fp8e4m3d": 1, "fp8e4m3dsr": 1,
         "fp8e5m2d": 1, "fp8e5m2dsr": 1, "fp7e3m3d": 1, "fp7e3m3dsr": 1, "fp6e2m3d": 1, "fp6e2m3dsr": 1, "fp6e3m2d": 1,
         "fp6e3m2dsr": 1, "fp5e2m2d": 1, "fp5e2m2dsr": 1, "fp5e3m1d": 1, "fp5e3m1dsr": 1, "fp4e2m1d": 1, "fp4e2m1dsr": 1,
         "q32d": 4, "q16d": 2, "q16dsr": 2, "q12dsr": 2, "q8d": 1, "q8dsr": 1, "q6dsr": 1, "q5dsr": 1, "q4dsr": 1, "oz64": 8}
grid = ["--nx", 70, "--ny", 34, "--nz", 6, "--steps", 40, "--seed", 11]
n = 70 * 34 * 6

ref = t.hotspot("ref-fp64", "--precision", "fp64", *grid)
ref_state = os.path.join(ref["_dir"], "final_state.bin")
errors = {}
for p, b in BYTES.items():
    cpu = t.hotspot(f"cpu-{p}", "--precision", p, *grid, "--cpu-check", exe="hotspot3d_nofma")
    t.check(cpu["cpu_check"]["bitwise_equal"], f"{p}: GPU (sem FMA) == CPU bit a bit "
            f"(diferenças {cpu['cpu_check']['mismatch_count']}, máx. {cpu['cpu_check']['max_abs_diff']:.3g})")
    a = t.hotspot(f"a-{p}", "--precision", p, *grid)
    c = t.hotspot(f"b-{p}", "--precision", p, *grid)
    t.check(same_bytes(os.path.join(a["_dir"], "final_state.bin"), os.path.join(c["_dir"], "final_state.bin")),
            f"{p}: determinismo no build de produção")
    w = t.hotspot(f"w-{p}", "--precision", p, *grid, "--warmup-ms", 20)
    t.check(same_bytes(os.path.join(a["_dir"], "final_state.bin"), os.path.join(w["_dir"], "final_state.bin")),
            f"{p}: aquecimento por tempo não altera o estado")
    t.check(a["output"]["nonfinite_count"] == 0 and a["memory"]["storage_bytes_per_cell"] == b
            and a["memory"]["app_device_bytes"] == 3 * n * b and a["output"]["dtype"] == "f64"
            and a["build"]["kernel_local_bytes"] == 0,
            f"{p}: estado finito, {b} B por célula, pilha do kernel {a['build']['kernel_local_bytes']} B")
    errors[p] = t.compare(ref_state, "f64", os.path.join(a["_dir"], "final_state.bin"), "f64")

# 2. Forma de incremento: mesma discretização
t.check(errors["q32d"]["max_abs_error"] < 1e-3, f"q32d perto do FP64: erro máximo {errors['q32d']['max_abs_error']:.3g} K")
t.check(errors["fp32d"]["max_abs_error"] < 2e-2, f"fp32d perto do FP64: erro máximo {errors['fp32d']['max_abs_error']:.3g} K")

# 3. Arredondamento estocástico contra a estagnação: caso cúbico mais longo, em que o incremento fica abaixo da resolução
long = ["--nx", 48, "--ny", 48, "--nz", 48, "--steps", 3000, "--seed", 5]
rl = t.hotspot("ref-long", "--precision", "fp64", *long)
rs = os.path.join(rl["_dir"], "final_state.bin")
def err(p):
    a = t.hotspot(f"long-{p}", "--precision", p, *long)
    return t.compare(rs, "f64", os.path.join(a["_dir"], "final_state.bin"), "f64")["relative_l2_error"]
for rn, sr in (("q8d", "q8dsr"), ("fp8e4m3d", "fp8e4m3dsr"), ("fp8e5m2d", "fp8e5m2dsr"), ("fp16d", "fp16dsr"), ("bf16d", "bf16dsr"),
               ("fp6e2m3d", "fp6e2m3dsr"), ("fp5e2m2d", "fp5e2m2dsr"), ("fp4e2m1d", "fp4e2m1dsr")):
    a, b = err(rn), err(sr)
    t.check(b < a, f"estocástico reduz o erro: {rn} {a:.3g} -> {sr} {b:.3g}")
fp16s_run = t.hotspot("long-fp16s", "--precision", "fp16s", *long)
fp16s = t.compare(rs, "f64", os.path.join(fp16s_run["_dir"], "final_state.bin"), "f16")["relative_l2_error"]
q16 = err("q16dsr")
t.check(q16 < 0.1 * fp16s, f"ponto fixo de 16 bits com sorteio contra FP16 absoluto: {fp16s:.3g} -> {q16:.3g}")

# 4. Ozaki
oz = t.hotspot("oz-prod", "--precision", "oz64", *grid)
t.check(errors["oz64"]["relative_l2_error"] < 1e-13, f"oz64 no nível do FP64: L2 relativo {errors['oz64']['relative_l2_error']:.3g}")
t.check(oz["config"]["fp64_kind"] == "emulated", "oz64 marcado como FP64 emulado")
ops, found = ptx_fp64_instructions(
    t.device_ptx(os.path.join("applications", "hotspot3d", "hotspot3d_main.cu"), "-DSTENCIL_FMAD=1",
                 "-I" + os.path.join(ROOT, "applications", "hotspot3d"), "-I" + os.path.join(ROOT, "applications", "common"),
                 "-I" + os.path.join(t.build, "generated")), "hotspot_ozaki_kernel")
t.check(found >= 1 and not ops, f"kernel de Ozaki sem instrução FP64 no PTX ({len(ops)} em {found} entrada(s))")

# 5. Região invariante: a solução fica dentro do intervalo do ponto fixo, definido antes da execução
q = t.hotspot("sat-q16", "--precision", "q16dsr", *grid)
codec = q["config"]["storage_codec"]
t.check(q["output"]["min"] >= codec["temperature_offset"] and q["output"]["max"] <= codec["temperature_offset"] + 65535 * codec["temperature_lsb"]
        and q["output"]["max"] <= ref["output"]["max"] + 2 * codec["temperature_lsb"],
        f"q16dsr: estado em [{q['output']['min']:.2f}, {q['output']['max']:.2f}] K, resolução {codec['temperature_lsb']:.2e} K")

# 6. Não coube: recusa rápida, com status próprio
t0 = time.monotonic()
r = t.hotspot("too-big", "--precision", "fp8e4m3s", "--nx", 5000, "--ny", 5000, "--nz", 5000, "--steps", 1, "--dt-scale", 0.01, expect=5)
elapsed = time.monotonic() - t0
t.check(r["status"] == "resource_unavailable" and elapsed < 20, f"malha grande demais: {r['status']} em {elapsed:.1f} s")
t.finish()
