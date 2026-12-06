"""Leapfrog do Fletcher na forma incremental (estratégia C1 do Paper 1, docs/11).

As políticas exmyi (FP32, com formatos lógicos) e fp64i (FP64) guardam o estado p^n e o incremento de meio passo
u^n = p^n - p^{n-1} em buffers próprios: u^{n+1} = u^n + dt² L(p^n) e p^{n+1} = p^n + u^{n+1}. Em aritmética exata é o
leapfrog do original, com a fonte somada a p e a u. Verificações:
1. Equivalência: fp64i contra o fp64 original em p e q, no fim e ao longo do tempo (amostras a cada 20 passos), com a
   borda e a camada absorvente incluídas no estado final. A diferença tem de ficar no nível do arredondamento do FP64,
   e os dois não podem ser iguais bit a bit (o kernel incremental é outro caminho).
2. exmyi sem formatos: erro contra o fp64 da mesma ordem do fp32 original.
3. Identidade: estado e incremento em E8M23 (caminho lógico) iguais byte a byte ao exmyi sem formatos.
4. Formatos ativos: o incremento num formato reduzido muda o resultado; SR determinístico por semente; diagnósticos
   das escritas de p, q e do incremento; metadados (formatos, contrato, kernel, memória).
5. Recusas: o incremento fora do exmyi, --increment-rounding sem --increment-format e formatos lógicos no fp64i.
6. compute-sanitizer (se disponível): memcheck, initcheck, racecheck e synccheck com estado e incremento em SR.
"""
import json
import os
import shutil
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes

t = Test("test_incremental_leapfrog")
GRID = ["TTI", 24, 20, 18, 4, 12.5, 12.5, 12.5, .001, .08, 32, 8]  # a malha de test_logical_formats (blocos parciais)
STEPS = 80


def fletcher(policy, tag, *extra, expect=0):
    out = os.path.join(t.out, tag)
    binary = "fletcher" if policy == "fp32" else "fletcher_" + policy
    p = t.run([t.exe(binary + "/fletcher_CUDA"), *GRID, "--output-dir", out, "--mode", "validate", "--save-q",
               "--nvml-interval-ms", 0, "--rounding-seed", 7, *extra], expect=expect)
    if expect != 0:
        return p
    with open(os.path.join(out, "result.json")) as f:
        r = json.load(f)
    r["_dir"] = out
    return r


def compare(ref, cand, name):
    return t.compare(os.path.join(ref["_dir"], name), ref["output"]["dtype"], os.path.join(cand["_dir"], name),
                     cand["output"]["dtype"])


def nc(r):
    return r["config"]["numerical_contract"]


# --- 1. Equivalência em FP64 --------------------------------------------------------------------------------------
SAMPLES = ("--state-every", 20, "--state-stride", 1)
fp64 = fletcher("fp64", "fp64", *SAMPLES)
fp64i = fletcher("fp64i", "fp64i", *SAMPLES)
t.check(nc(fp64i)["kernel"] == "kernel_propagate_incremental" and nc(fp64)["kernel"] == "kernel_propagate",
        "fp64i usa o kernel incremental, fp64 o original")
for name in ("final_state.bin", "final_state_q.bin"):
    e = compare(fp64, fp64i, name)
    print(name, "fp64i x fp64", e["relative_l2_error"], e["max_abs_error_rel_reference_max"], e["max_abs_error"])
    t.check(e["nonfinite_candidate"] == 0 and e["reference_max_abs"] > 0, f"fp64i: {name} finito e não nulo")
    t.check(e["relative_l2_error"] <= 1e-12 and e["max_abs_error_rel_reference_max"] <= 1e-12,
            f"fp64i x fp64: {name} igual no arredondamento do FP64 (L2 relativo {e['relative_l2_error']:.2e})")
    t.check(not e["bitwise_equal"], f"fp64i x fp64: {name} não idêntico bit a bit (outra ordem de operações)")
for step in range(20, STEPS + 1, 20):
    for folder in ("states", "states_q"):
        name = os.path.join(folder, f"step_{step:08d}.bin")
        e = compare(fp64, fp64i, name)
        t.check(e["nonfinite_candidate"] == 0 and e["relative_l2_error"] <= 1e-12,
                f"fp64i x fp64 no passo {step} ({folder}): L2 relativo {e['relative_l2_error']:.2e}")

# --- 2. FP32 incremental contra o FP64 -----------------------------------------------------------------------------
fp32 = fletcher("fp32", "fp32")
plain = fletcher("exmyi", "exmyi")
t.check(nc(plain)["kernel"] == "kernel_propagate_incremental" and "logical_formats" not in plain["config"],
        "exmyi sem formatos: kernel incremental, sem formatos lógicos registrados")
for name in ("final_state.bin", "final_state_q.bin"):
    original, incremental = compare(fp64, fp32, name), compare(fp64, plain, name)
    print(name, "erro L2 relativo contra o fp64: fp32", original["relative_l2_error"], "exmyi",
          incremental["relative_l2_error"])
    t.check(incremental["nonfinite_candidate"] == 0 and 0 < incremental["relative_l2_error"] <= max(
        10 * original["relative_l2_error"], 1e-6), f"exmyi: {name} com erro da ordem do fp32 contra o fp64")
    t.check(not same_bytes(os.path.join(fp32["_dir"], name), os.path.join(plain["_dir"], name)),
            f"exmyi x fp32: {name} difere (outra formulação)")
fp32_info, plain_info = fp32["config"], plain["config"]

# --- 3. Identidade do caminho lógico -------------------------------------------------------------------------------
identity = fletcher("exmyi", "exmyi-e8m23", "--state-format", "e8m23", "--increment-format", "e8m23")
for name in ("final_state.bin", "final_state_q.bin"):
    t.check(same_bytes(os.path.join(plain["_dir"], name), os.path.join(identity["_dir"], name)),
            f"exmyi com estado e incremento E8M23 (caminho lógico): {name} byte a byte igual ao exmyi sem formatos")
t.check(identity["output"]["final_checksum"] == plain["output"]["final_checksum"] != "",
        "exmyi E8M23: checksum final (p, q e u) igual ao exmyi sem formatos")

# --- 4. Formatos ativos --------------------------------------------------------------------------------------------
inc = fletcher("exmyi", "exmyi-inc-e8m10", "--increment-format", "e8m10", "--diagnostics")
t.check(not same_bytes(os.path.join(plain["_dir"], "final_state.bin"), os.path.join(inc["_dir"], "final_state.bin")),
        "exmyi incremento E8M10: o arredondamento do incremento muda o estado")
lf = inc["config"]["logical_formats"]
t.check(lf["increment"] == "e8m10" and lf["increment_bits"] == 19 and lf["increment_rounding"] == "nearest" and
        lf["state"] is None and lf["model"] is None, "exmyi incremento E8M10: formatos registrados")
t.check(nc(inc)["quantization_points"] == "increment_store" and nc(inc)["rounding"] == "nearest" and
        nc(inc)["backend"] == "logical_format_emulation_on_fp32", "exmyi incremento E8M10: contrato")
d = inc["numerical_diagnostics"]
cells = (GRID[1] - 8) * (GRID[2] - 8) * (GRID[3] - 8) * STEPS  # interior atualizado: borda de 4 pontos (STENCIL_R)
for field in ("p", "q", "increment_p", "increment_q"):
    t.check(field in d and d[field]["stores"] > 0 and d[field]["nonfinite_before_store"] == 0,
            f"exmyi incremento E8M10: diagnóstico das escritas de {field}")
t.check(d["increment_p"]["stores"] == d["p"]["stores"], "exmyi: uma escrita do incremento por escrita do estado")
print("escritas por campo", d["p"]["stores"], "interior x passos (com a camada absorvente)", cells)

both = ("--state-format", "e8m7", "--state-rounding", "stochastic", "--increment-format", "e8m10",
        "--increment-rounding", "stochastic")
a = fletcher("exmyi", "exmyi-sr-a", *both)
b = fletcher("exmyi", "exmyi-sr-b", *both)
c = fletcher("exmyi", "exmyi-sr-seed8", *both, "--rounding-seed", 8)
for name in ("final_state.bin", "final_state_q.bin"):
    t.check(same_bytes(os.path.join(a["_dir"], name), os.path.join(b["_dir"], name)),
            f"exmyi SR no estado e no incremento: {name} determinístico")
    t.check(not same_bytes(os.path.join(a["_dir"], name), os.path.join(c["_dir"], name)),
            f"exmyi SR: outra semente muda {name}")
    e = compare(fp64, a, name)
    t.check(e["nonfinite_candidate"] == 0 and e["relative_l2_error"] < 0.5, f"exmyi SR: {name} finito e próximo do fp64")
lf = a["config"]["logical_formats"]
t.check(lf["state"] == "e8m7" and lf["state_rounding"] == "stochastic" and lf["increment"] == "e8m10" and
        lf["increment_rounding"] == "stochastic", "exmyi SR: formatos registrados")
t.check(nc(a)["quantization_points"] == "state_store; increment_store" and
        nc(a)["rounding"] == "rn_arithmetic; stochastic_u32_state_store; stochastic_u32_increment_store" and
        a["config"]["precision_storage"] == "logical-e8m7", "exmyi SR: contrato com os dois pontos de quantização")
inc_sr = fletcher("exmyi", "exmyi-inc-sr", "--increment-format", "e8m10", "--increment-rounding", "stochastic")
t.check(nc(inc_sr)["rounding"] == "rn_arithmetic; stochastic_u32_increment_store" and
        not same_bytes(os.path.join(inc["_dir"], "final_state.bin"), os.path.join(inc_sr["_dir"], "final_state.bin")),
        "exmyi incremento SR: contrato e estado diferentes do RN")

# --- 5. Recusas ----------------------------------------------------------------------------------------------------
p = fletcher("exmy", "exmy-increment", "--increment-format", "e8m10", expect=2)
t.check("invalid_argument" in p.stderr, "exmy recusa --increment-format (código 2)")
p = fletcher("exmyi", "exmyi-rounding-alone", "--increment-rounding", "stochastic", expect=2)
t.check("invalid_argument" in p.stderr, "exmyi recusa --increment-rounding sem --increment-format (código 2)")
p = fletcher("fp64i", "fp64i-state", "--state-format", "e8m23", expect=2)
t.check("invalid_argument" in p.stderr, "fp64i recusa formatos lógicos (código 2)")
p = fletcher("exmyi", "exmyi-bad", "--increment-format", "e9m10", expect=None)
t.check(p.returncode != 0 and "formato lógico inválido" in p.stderr, "exmyi recusa o formato e9m10")

# --- 6. compute-sanitizer ------------------------------------------------------------------------------------------
cs = os.path.join(os.environ.get("CUDA_BIN_DIR", ""), "compute-sanitizer")
cs = cs if os.access(cs, os.X_OK) else shutil.which("compute-sanitizer")
CLEAN = re.compile(r"ERROR SUMMARY: 0 errors|RACECHECK SUMMARY: 0 hazards displayed \(0 errors, 0 warnings\)")
if cs:
    for build, extra in (("fletcher_exmyi", both), ("fletcher_fp64i", ())):
        for tool in ("memcheck", "initcheck", "racecheck", "synccheck"):
            tag = f"{build}-{tool}"
            out = os.path.join(t.out, tag)
            p = t.run([cs, "--tool", tool, "--error-exitcode", 9, t.exe(build + "/fletcher_CUDA"), "TTI", 21, 13, 11, 2,
                       12.5, 12.5, 12.5, 0.001, 0.011, 16, 16, "--output-dir", out, "--mode", "validate",
                       "--nvml-interval-ms", 0, "--warmup-ms", 1, "--receivers", "14,10,9;3,3,3", *extra], expect=None)
            t.check(p.returncode == 0 and CLEAN.search(p.stdout) is not None and
                    os.path.getsize(os.path.join(out, "final_state.bin")) > 0, f"{tag}: código {p.returncode}")
else:
    print("compute-sanitizer indisponível: parte 6 pulada")
t.finish()
