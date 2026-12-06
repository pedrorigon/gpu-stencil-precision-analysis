"""Formatos lógicos (E, M) escolhidos na execução (A1 e C2 do Paper 1, docs/11).

Fletcher: as políticas exmy e exmynd guardam o estado em FP32 e o arredondam ao formato em cada escrita; os coeficientes
do meio são arredondados no host. HotSpot3D: a estratégia exmyd guarda estado e potência com os valores do formato do
estado e pode arredondar o incremento antes da soma. Onde o formato já existe como estratégia, o resultado tem de ser
o dela, valor a valor (Fletcher) ou byte a byte (HotSpot3D, estado decodificado em FP64), inclusive com arredondamento
estocástico e a mesma semente. Onde não existe, a referência CPU do HotSpot3D confere a aritmética. Os metadados
registram formatos, bits e arredondamentos, e as combinações inválidas são recusadas.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes

t = Test("test_logical_formats")
GRID = ["TTI", 24, 20, 18, 4, 12.5, 12.5, 12.5, .001, .08, 32, 8]  # a malha de test_precision_v2 (blocos parciais)


def fletcher(policy, tag, *extra, expect=0):
    out = os.path.join(t.out, tag)
    binary = "fletcher" if policy == "fp32" else "fletcher_" + policy
    p = t.run([t.exe(binary + "/fletcher_CUDA"), *GRID, "--output-dir", out, "--mode", "validate", "--save-q",
               "--nvml-interval-ms", 0, "--rounding-seed", 7, *extra], expect=expect)
    if expect != 0:  # recusa esperada ou só o código (expect=None): sem result.json
        return p
    with open(os.path.join(out, "result.json")) as f:
        r = json.load(f)
    r["_dir"] = out
    return r


def same_fields(a, b, what):
    """p e q finais de a e b iguais valor a valor (os dtypes podem diferir: FP16 nativo e E5M10 lógico em FP32)."""
    for name in ("final_state.bin", "final_state_q.bin"):
        e = t.compare(os.path.join(a["_dir"], name), a["output"]["dtype"], os.path.join(b["_dir"], name),
                      b["output"]["dtype"])
        t.check(e["max_abs_error"] == 0 and e["nonfinite_candidate"] == 0, f"{what}: {name} igual valor a valor")


# --- Fletcher -------------------------------------------------------------------------------------------------------
fp32 = fletcher("fp32", "f-fp32")
plain = fletcher("exmy", "f-exmy")
for name in ("final_state.bin", "final_state_q.bin"):
    t.check(same_bytes(os.path.join(fp32["_dir"], name), os.path.join(plain["_dir"], name)),
            f"exmy sem formatos: {name} byte a byte igual ao fp32")
t.check("logical_formats" not in plain["config"], "exmy sem formatos não registra formatos lógicos")
identity = fletcher("exmy", "f-exmy-e8m23", "--state-format", "e8m23", "--model-format", "e8m23")
for name in ("final_state.bin", "final_state_q.bin"):
    t.check(same_bytes(os.path.join(fp32["_dir"], name), os.path.join(identity["_dir"], name)),
            f"exmy com E8M23 no estado e no modelo (caminho lógico): {name} byte a byte igual ao fp32")

# Estado lógico x armazenamento nativo (o kernel converte com RN; SR com o mesmo sorteio por ponto e passo).
for fmt, rounding, native in (("e5m10", "nearest", "fp16s"), ("e5m10", "stochastic", "fp16ssr"),
                              ("e8m7", "nearest", "bf16s"), ("e8m7", "stochastic", "bf16ssr")):
    r = fletcher("exmy", f"f-exmy-{fmt}-{rounding}", "--state-format", fmt, "--state-rounding", rounding)
    same_fields(fletcher(native, "f-" + native), r, f"exmy estado {fmt} {rounding} x {native}")
    lf, nc = r["config"]["logical_formats"], r["config"]["numerical_contract"]
    bits = {"e5m10": 16, "e8m7": 16}[fmt]
    t.check(lf["state"] == fmt and lf["state_bits"] == bits and lf["state_rounding"] == rounding and lf["model"] is None,
            f"exmy {fmt} {rounding}: formatos lógicos registrados")
    t.check(r["config"]["precision_storage"] == "logical-" + fmt and nc["storage_format"] == "logical-" + fmt and
            nc["storage_bits_per_value"] == 32 and nc["storage_only_reduction"] and
            nc["backend"] == "logical_format_emulation_on_fp32" and nc["quantization_points"] == "state_store",
            f"exmy {fmt} {rounding}: contrato de armazenamento lógico em FP32")
    t.check((nc["rounding"] != "nearest") == (rounding == "stochastic"), f"exmy {fmt} {rounding}: arredondamento no contrato")
other_seed = fletcher("exmy", "f-exmy-e5m10-sr-seed8", "--state-format", "e5m10", "--state-rounding", "stochastic",
                      "--rounding-seed", 8)
t.check(not same_bytes(os.path.join(t.out, "f-exmy-e5m10-stochastic", "final_state.bin"),
                       os.path.join(other_seed["_dir"], "final_state.bin")), "exmy SR: outra semente muda o estado")

# Coeficientes lógicos x modelo nativo. Os valores enviados são os da conversão de host do CUDA para BF16 em todo
# float (runtime_format_cuda_check), mas o kernel de fp32mbf16 lê o modelo em BF16, e com a contração de FMA ligada o
# compilador pareia de outro jeito 6 das 525 operações de ponto flutuante do lado direito (a*b + c*d vira fma(c, d, a*b)
# num e fma(a, b, c*d) no outro). Por isso a comparação é por magnitude: com o estado em FP32, a diferença para o
# fp32mbf16 tem de ficar muito abaixo do efeito do próprio arredondamento do modelo (fp32 x fp32mbf16).
r = fletcher("exmy", "f-exmy-model-e8m7", "--model-format", "e8m7")
mbf16 = fletcher("fp32mbf16", "f-fp32mbf16")
for name in ("final_state.bin", "final_state_q.bin"):
    model_effect = t.compare(os.path.join(mbf16["_dir"], name), "f32", os.path.join(fp32["_dir"], name), "f32")
    pairing = t.compare(os.path.join(mbf16["_dir"], name), "f32", os.path.join(r["_dir"], name), "f32")
    print(name, "fp32 x fp32mbf16", model_effect["relative_l2_error"], "exmy E8M7 x fp32mbf16",
          pairing["relative_l2_error"], flush=True)
    t.check(model_effect["relative_l2_error"] > 0 and
            pairing["relative_l2_error"] <= 1e-2 * model_effect["relative_l2_error"],
            f"exmy modelo E8M7: {name} a menos de 1% do efeito do modelo BF16 em relação ao fp32mbf16")
t.check(r["config"]["precision_model"] == "logical-e8m7" and r["config"]["logical_formats"]["state"] is None and
        r["config"]["numerical_contract"]["quantization_points"] == "model_setup",
        "exmy modelo E8M7: modelo lógico registrado, estado em FP32")
# Estado e modelo juntos: os dois caminhos já conferidos acima, combinados, finitos, determinísticos e registrados.
a = fletcher("exmy", "f-exmy-e5m10-model-e8m7", "--state-format", "e5m10", "--model-format", "e8m7")
b = fletcher("exmy", "f-exmy-e5m10-model-e8m7-again", "--state-format", "e5m10", "--model-format", "e8m7")
t.check(same_bytes(os.path.join(a["_dir"], "final_state.bin"), os.path.join(b["_dir"], "final_state.bin")) and
        a["config"]["numerical_contract"]["quantization_points"] == "state_store; model_setup" and
        a["config"]["logical_formats"]["state"] == "e5m10" and a["config"]["logical_formats"]["model"] == "e8m7",
        "exmy estado E5M10 e modelo E8M7: determinístico e registrado")

# Formatos sem equivalente compilado: finitos, determinísticos e com os bits registrados.
for fmt in ("e6m9", "e8m15", "e8m3", "e5m10-finite", "e4m12-fn"):
    a = fletcher("exmy", "f-exmy-" + fmt, "--state-format", fmt)
    b = fletcher("exmy", "f-exmy-" + fmt + "-again", "--state-format", fmt)
    e = t.compare(os.path.join(t.out, "f-fp32", "final_state.bin"), "f32", os.path.join(a["_dir"], "final_state.bin"), "f32")
    t.check(e["nonfinite_candidate"] == 0, f"exmy {fmt}: estado finito")
    t.check(same_bytes(os.path.join(a["_dir"], "final_state.bin"), os.path.join(b["_dir"], "final_state.bin")),
            f"exmy {fmt}: execução determinística")
    e_, m_ = fmt.split("-")[0][1:].split("m")
    t.check(a["config"]["logical_formats"]["state_bits"] == 1 + int(e_) + int(m_), f"exmy {fmt}: bits registrados")

# Adimensional: sem formatos é o fp32nd; com E2M1 finito, um coeficiente do domínio vira 0 e a carga é recusada.
nd = fletcher("exmynd", "f-exmynd")
fp32nd = fletcher("fp32nd", "f-fp32nd")
nd_identity = fletcher("exmynd", "f-exmynd-e8m23", "--state-format", "e8m23", "--model-format", "e8m23")
for name in ("final_state.bin", "final_state_q.bin"):
    t.check(same_bytes(os.path.join(fp32nd["_dir"], name), os.path.join(nd["_dir"], name)),
            f"exmynd sem formatos: {name} byte a byte igual ao fp32nd")
    t.check(same_bytes(os.path.join(fp32nd["_dir"], name), os.path.join(nd_identity["_dir"], name)),
            f"exmynd com E8M23: {name} byte a byte igual ao fp32nd")
r = fletcher("exmynd", "f-exmynd-model-e5m10", "--model-format", "e5m10")
t.check(r["config"]["precision_model"] == "logical-e5m10-dt2", "exmynd modelo E5M10: modelo adimensional registrado")
p = fletcher("exmynd", "f-exmynd-model-e2m1", "--model-format", "e2m1-finite", expect=6)
t.check("domain_unsupported" in p.stderr and "e2m1-finite" in p.stderr,
        "exmynd modelo E2M1 finito: coeficiente do domínio zerado, domain_unsupported (código 6)")

# Recusas: opções numa política sem formatos lógicos, formatos fora do domínio e arredondamento sem formato.
p = fletcher("fp32", "f-fp32-refuse", "--state-format", "e5m10", expect=2)
t.check("invalid_argument" in p.stderr, "fp32 recusa --state-format (código 2)")
p = fletcher("exmy", "f-exmy-rounding-alone", "--state-rounding", "stochastic", expect=2)
t.check("invalid_argument" in p.stderr, "exmy recusa --state-rounding sem --state-format (código 2)")
for bad in ("e9m3", "e5m24", "e8m7-fn", "e5m10-ieee", "e05m10", "E5M10", "e5m"):
    p = fletcher("exmy", "f-exmy-bad", "--state-format", bad, expect=None)
    t.check(p.returncode != 0 and "formato lógico inválido" in p.stderr, f"exmy recusa o formato {bad!r}")

# --- HotSpot3D ------------------------------------------------------------------------------------------------------
SMALL = ["--nx", 19, "--ny", 17, "--nz", 7, "--steps", 13, "--rounding-seed", 7]


def hotspot(tag, precision, *extra, expect=0):
    return t.hotspot(tag, "--precision", precision, *SMALL, "--cpu-check", *extra, exe="hotspot3d_nofma", expect=expect)


for fmt, compiled in (("e5m10", "fp16d"), ("e8m7", "bf16d"), ("e4m3-fn", "fp8e4m3d"), ("e5m2", "fp8e5m2d"),
                      ("e3m3-finite", "fp7e3m3d"), ("e2m3-finite", "fp6e2m3d"), ("e3m2-finite", "fp6e3m2d"),
                      ("e2m2-finite", "fp5e2m2d"), ("e3m1-finite", "fp5e3m1d"), ("e2m1-finite", "fp4e2m1d")):
    for rounding, suffix in (("nearest", ""), ("stochastic", "sr")):
        ref = hotspot(f"h-{compiled}{suffix}", compiled + suffix)
        r = hotspot(f"h-exmyd-{fmt}-{rounding}", "exmyd", "--state-format", fmt, "--state-rounding", rounding)
        t.check(same_bytes(os.path.join(ref["_dir"], "final_state.bin"), os.path.join(r["_dir"], "final_state.bin")),
                f"exmyd {fmt} {rounding}: estado final byte a byte igual ao {compiled}{suffix}")
        t.check(r["cpu_check"]["bitwise_equal"], f"exmyd {fmt} {rounding}: GPU igual à referência CPU")
        t.check(r["config"]["storage_codec"] == ref["config"]["storage_codec"],
                f"exmyd {fmt} {rounding}: mesma faixa centrada do {compiled}{suffix}")
        lf, nc = r["config"]["logical_formats"], r["config"]["numerical_contract"]
        t.check(lf["state"] == fmt and lf["state_rounding"] == rounding and lf["increment"] is None and
                r["config"]["rounding"] == rounding and nc["storage_format"] == "logical-" + fmt and
                nc["storage_bits_per_value"] == 32 and nc["backend"] == "logical_format_emulation_on_fp32",
                f"exmyd {fmt} {rounding}: formatos e contrato registrados")

# Incremento arredondado antes da soma, com estado em FP32 ou reduzido: só a referência CPU confere.
for extra in (("--increment-format", "e5m10"),
              ("--increment-format", "e5m10", "--increment-rounding", "stochastic"),
              ("--state-format", "e8m10", "--state-rounding", "stochastic", "--increment-format", "e4m3-fn",
               "--increment-rounding", "stochastic")):
    tag = "h-exmyd-inc-" + "-".join(str(x).lstrip("-") for x in extra)
    r = hotspot(tag, "exmyd", *extra)
    t.check(r["cpu_check"]["bitwise_equal"] and r["output"]["nonfinite_count"] == 0,
            f"exmyd {' '.join(map(str, extra))}: GPU igual à referência CPU")
    lf, nc = r["config"]["logical_formats"], r["config"]["numerical_contract"]
    t.check(lf["increment"] == extra[extra.index("--increment-format") + 1] and
            nc["quantization_points"] == "increment_before_sum; state_store",
            f"exmyd {' '.join(map(str, extra))}: incremento registrado")
plain_h = hotspot("h-exmyd", "exmyd")
t.check(plain_h["config"]["logical_formats"]["state"] == "e8m23" and plain_h["cpu_check"]["bitwise_equal"],
        "exmyd sem formatos: E8M23 (FP32) na forma centrada, igual à referência CPU")
inc_identity = hotspot("h-exmyd-inc-e8m23", "exmyd", "--increment-format", "e8m23")
t.check(same_bytes(os.path.join(plain_h["_dir"], "final_state.bin"), os.path.join(inc_identity["_dir"], "final_state.bin")),
        "exmyd com incremento E8M23: igual sem incremento")

# Diagnósticos (X1): a conversão do próprio incremento, à parte do estado. Com o estado em FP32, a unidade do estado é
# pequena, e os incrementos desta malha passam do maior E2M1 finito (6 unidades): saturam e contam como fora da faixa.
# Com o estado também em E2M1, a unidade do estado é grande, e os incrementos ficam abaixo de meio subnormal (0,25):
# viram 0 e contam como zerados.
DIAG = ("--mode", "validate", "--diagnostics")
coarse = hotspot("h-exmyd-inc-diag", "exmyd", "--increment-format", "e2m1-finite", *DIAG)
nd = coarse["numerical_diagnostics"]
t.check(set(nd) >= {"temperature", "increment"} and nd["increment"]["stores"] == nd["temperature"]["stores"] > 0 and
        nd["increment"]["out_of_range_before_store"] > 0 and
        nd["increment"]["nonzero_update_rounded_away"] == nd["increment"]["nonzero_rounded_to_zero"] and
        "increment_conversion" in nd["scope"] and coarse["cpu_check"]["bitwise_equal"],
        "exmyd com incremento E2M1: diagnóstico conta os incrementos fora da faixa, com a GPU igual à referência CPU")
flushed = hotspot("h-exmyd-inc-diag-flush", "exmyd", "--state-format", "e2m1-finite", "--increment-format",
                  "e2m1-finite", *DIAG)
nf = flushed["numerical_diagnostics"]["increment"]
t.check(nf["stores"] > 0 and nf["nonzero_rounded_to_zero"] > 0 and
        nf["nonzero_update_rounded_away"] == nf["nonzero_rounded_to_zero"] and flushed["cpu_check"]["bitwise_equal"],
        "exmyd com estado e incremento E2M1: diagnóstico conta os incrementos zerados, com a GPU igual à referência CPU")
fine = hotspot("h-exmyd-inc-diag-e8m23", "exmyd", "--increment-format", "e8m23", *DIAG)
t.check(fine["numerical_diagnostics"]["increment"]["nonzero_rounded_to_zero"] == 0 and
        fine["numerical_diagnostics"]["increment"]["out_of_range_before_store"] == 0,
        "exmyd com incremento E8M23: nenhum incremento zerado ou fora da faixa")
state_only = hotspot("h-exmyd-state-diag", "exmyd", "--state-format", "e5m10", *DIAG)
t.check("increment" not in state_only["numerical_diagnostics"] and
        "increment_conversion" not in state_only["numerical_diagnostics"]["scope"],
        "exmyd sem formato de incremento: sem diagnóstico de incremento")

for args, what in ((("--precision", "fp16d", "--state-format", "e5m10"), "--state-format fora do exmyd"),
                   (("--precision", "exmyd", "--increment-rounding", "stochastic"), "--increment-rounding sem formato"),
                   (("--precision", "exmyd", "--state-format", "e9m3"), "formato fora do domínio"),
                   (("--precision", "exmyd", "--state-rounding", "up"), "arredondamento desconhecido")):
    p = t.run([t.exe("hotspot3d_nofma"), *args, *SMALL, "--output-dir", os.path.join(t.out, "h-refuse"),
               "--nvml-interval-ms", 0], expect=2)
    t.check(p.returncode == 2, f"hotspot3d recusa {what} (código 2)")

t.finish()
