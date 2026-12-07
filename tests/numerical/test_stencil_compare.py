"""Testes da ferramenta de métricas de acurácia stencil_compare (docs/05 §4, DEC-010).

Casos com resposta conhecida calculada independentemente em Python (frações exatas / math.fsum):
arrays idênticos; perturbação de k ulp num ponto; referência FP64 x candidato FP32 = float(ref);
valores não finitos; sinais opostos e zeros com sinal.
"""
import json
import math
import os
import struct
import sys
from array import array
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test  # noqa: E402

t = Test("test_stencil_compare")


def write(name, values, code):
    path = os.path.join(t.out, name)
    with open(path, "wb") as f:
        array(code, values).tofile(f)
    return path


def next_float(x, k=1):  # avança k representáveis em float32 (x > 0)
    i = struct.unpack("<i", struct.pack("<f", x))[0]
    return struct.unpack("<f", struct.pack("<i", i + k))[0]


ref = [300.0 + 0.37 * i for i in range(1000)]
ref32 = list(array("f", ref))  # valores exatamente representáveis em float32

# 1. idênticos
p = write("ref32.bin", ref32, "f")
c = t.compare(p, "f32", p, "f32")
t.check(c["bitwise_equal"] and c["relative_l2_error"] == 0 and c["ulp_max"] == 0 and c["max_abs_error"] == 0,
        "arrays idênticos: erro 0, ulp 0, bit a bit")

# 2. um ponto perturbado em 5 ulp (float32)
cand = list(ref32)
cand[123] = next_float(ref32[123], 5)
q = write("cand32.bin", cand, "f")
c = t.compare(p, "f32", q, "f32")
d = Fraction(cand[123]) - Fraction(ref32[123])
expected_l2 = math.sqrt(float(d * d)) / math.sqrt(math.fsum(x * x for x in ref32))
t.check(c["ulp_max"] == 5 and c["ulp_zero_count"] == 999 and c["max_abs_error_index"] == 123,
        f"perturbação de 5 ulp localizada (ulp_max={c['ulp_max']}, índice={c['max_abs_error_index']})")
t.check(c["max_abs_error"] == float(d) and math.isclose(c["relative_l2_error"], expected_l2, rel_tol=1e-12),
        "erro máximo e L2 relativo conferem com o cálculo independente")
t.check(c["bitwise_identical_count"] == 999 and not c["bitwise_equal"], "contagem de diferenças bit a bit")

# 3. referência FP64 vs candidato FP32 = float(ref): ULP no formato FP32 deve ser 0, erro absoluto não
p64 = write("ref64.bin", ref, "d")
c = t.compare(p64, "f64", p, "f32")
diffs = [Fraction(a) - Fraction(b) for a, b in zip(ref32, ref)]
expected_max = max(abs(x) for x in diffs)
t.check(c["ulp_max"] == 0 and c["ulp_format"] == "f32", "candidato = round_f32(referência) -> 0 ulp em FP32")
t.check(c["max_abs_error"] == float(expected_max) and c["bitwise_equal"] is None,
        f"erro de arredondamento da entrada medido ({c['max_abs_error']:.3e})")

# 4. não finitos contados e excluídos
cand = list(ref32)
cand[0], cand[1] = float("nan"), float("inf")
q = write("nonfinite.bin", cand, "f")
c = t.compare(p, "f32", q, "f32")
t.check(c["nonfinite_candidate"] == 2 and c["n_compared"] == 998 and c["max_abs_error"] == 0,
        "NaN/Inf contados à parte e excluídos das normas")

# 5. zeros com sinal e travessia de zero
p = write("zeros_ref.bin", [0.0, -0.0, 1e-45, -1e-45], "f")
q = write("zeros_cand.bin", [-0.0, 0.0, -1e-45, 1e-45], "f")
c = t.compare(p, "f32", q, "f32")
# +0/-0: 0 ulp; menor subnormal positivo vs negativo: 2 ulp (passa por zero)
t.check(c["ulp_max"] == 2 and c["ulp_zero_count"] == 2, f"zeros com sinal (0 ulp) e travessia de zero (2 ulp): {c['ulp_max']}")

# 6. referência nula: L2 relativo indefinido (null), norma da diferença informada
p = write("zero_ref.bin", [0.0] * 4, "d")
q = write("zero_cand.bin", [0.0, 0.0, 0.0, 1e-3], "d")
c = t.compare(p, "f64", q, "f64")
t.check(c["relative_l2_error"] is None and c["diff_l2_norm"] == 1e-3, "denominador nulo -> relative_l2_error null")


# 7. formatos de 8 e 16 bits (DEC-004): ULP no formato do candidato; FP8 com escala e deslocamento
def write_bits(name, values, code):  # 'H': padrões de 16 bits; 'B': de 8 bits
    return write(name, values, code)


def compare_ext(ref_path, ref_dtype, cand_path, cand_dtype, *extra, expect=0):
    p = t.run([t.exe("stencil_compare"), "--reference", ref_path, "--reference-dtype", ref_dtype,
               "--candidate", cand_path, "--candidate-dtype", cand_dtype, *extra], expect=expect)
    return json.loads(p.stdout) if expect == 0 else p


def f16_bits(x):  # struct "e": IEEE half com arredondamento ao par
    return struct.unpack("<H", struct.pack("<e", x))[0]


p = write("mf_ref.bin", [1.0, 2.0, 65504.0, 0.1], "d")
q = write_bits("mf_f16.bin", [0x3C01, 0x4000, 0x7BFF, f16_bits(0.1)], "H")
c = compare_ext(p, "f64", q, "f16")
t.check(c["ulp_max"] == 1 and c["ulp_zero_count"] == 3 and c["max_abs_error"] == 2.0 ** -10
        and c["max_abs_error_index"] == 0, "FP16: 1 ulp em 1 + 2^-10; demais exatos após arredondar a referência")
p = write("mf_ref_bf.bin", [1.0, 3.0], "d")
q = write_bits("mf_bf16.bin", [0x3F81, 0x4040], "H")
c = compare_ext(p, "f64", q, "bf16")
t.check(c["ulp_max"] == 1 and c["ulp_zero_count"] == 1 and c["max_abs_error"] == 2.0 ** -7, "BF16: 1 ulp em 1 + 2^-7")
p = write("mf_ref_fp8.bin", [330.5, 330.0, 331.0], "d")
q = write_bits("mf_e4m3.bin", [0x48, 0x00, 0x51], "B")  # 4, 0 e 9 na escala 8 -> 330,5; 330; 331,125
c = compare_ext(p, "f64", q, "e4m3", "--candidate-scale", "8", "--candidate-offset", "330")
t.check(c["ulp_max"] == 1 and c["ulp_zero_count"] == 2 and c["max_abs_error"] == 0.125 and c["max_abs_error_index"] == 2,
        "E4M3 com escala 8 e deslocamento 330: valor decodificado e ULP no domínio codificado")
p = write("mf_ref_e5.bin", [330.0, 331.0], "d")
q = write_bits("mf_e5m2.bin", [0x00, 0x65], "B")  # 0 e 1280 na escala 1024 -> 330; 331,25
c = compare_ext(p, "f64", q, "e5m2", "--candidate-scale", "1024", "--candidate-offset", "330")
t.check(c["ulp_max"] == 1 and c["max_abs_error"] == 0.25, "E5M2 com escala 1024: 1 ulp, erro 0,25")
r = compare_ext(p, "f64", p, "f64", "--candidate-scale", "0", expect=2)
t.check(r.returncode == 2, "escala nula é uso inválido (código 2)")

# 8. escala também em 32/64 bits: referência com dt/2 do Fletcher, decodificada como armazenado / 4 (DEC-024)
p = write("halving_ref.bin", [4.0, 8.0, -2.0], "d")
q = write("halving_cand.bin", [1.0, 2.5, -0.5], "d")
c = compare_ext(p, "f64", q, "f64", "--reference-scale", "4")
t.check(c["max_abs_error"] == 0.5 and c["max_abs_error_index"] == 1 and c["reference_max_abs"] == 2.0
        and c["ulp_zero_count"] == 2 and c["reference"]["scale"] == 4.0,
        "referência f64 com escala 4: comparada como armazenado / 4")

# 9. critério do comparador do Fletcher (compare_fp.py): máximo acumulado de |referência| por plano z
p = write("planes_ref.bin", [0.125, -0.25, 1.0, 0.5], "d")
q = write("planes_cand.bin", [0.125, -0.21875, 1.0625, 0.5], "d")
c = compare_ext(p, "f64", q, "f64", "--shape", "2,1,2")
t.check(c["max_abs_error_rel_running_plane_max"] == 0.125 and c["max_abs_error_rel_reference_max"] == 0.0625,
        "Fletcher: erro relativo ao máximo acumulado por plano (0,125, no 1º plano) e ao máximo global (0,0625)")
c = compare_ext(p, "f64", q, "f64")
t.check("max_abs_error_rel_running_plane_max" not in c, "sem --shape, o critério por plano não é calculado")

# 9b. o mesmo critério no domínio físico (DEC-046): malha 3x3x3 com borda de 1 célula; na borda, a referência tem um
# valor ínfimo (1e-10) que o candidato zera, e o único ponto interno, (1,1,1), erra 0,0625 sobre 1,0.
ref_cube, cand_cube = [0.0] * 27, [0.0] * 27
ref_cube[0] = 1e-10
ref_cube[13], cand_cube[13] = 1.0, 1.0625
p = write("border_ref.bin", ref_cube, "d")
q = write("border_cand.bin", cand_cube, "d")
c = compare_ext(p, "f64", q, "f64", "--shape", "3,3,3", "--interior-border", "1")
t.check(c["max_abs_error_rel_running_plane_max"] == 1.0 and c["max_abs_error_rel_running_plane_max_interior"] == 0.0625
        and c["interior_border"] == 1 and c["n_compared_interior"] == 1,
        "Fletcher: a borda zerada dá 1 no critério original e fica fora do critério do domínio físico (0,0625)")
t.check(c["reference_l2_norm_interior"] == 1.0 and c["diff_l2_norm_interior"] == 0.0625
        and c["relative_l2_error_interior"] == 0.0625 and c["rmse_interior"] == 0.0625
        and c["mean_signed_error_interior"] == 0.0625,
        "DEC-050: normas, RMSE e erro assinado do único ponto interior")
c = compare_ext(p, "f64", q, "f64", "--shape", "3,3,3")
t.check("max_abs_error_rel_running_plane_max_interior" not in c, "sem --interior-border, só o critério original")
for extra in (("--shape", "3,3,3", "--interior-border", "2"), ("--interior-border", "1"),
              ("--shape", "3,3,3", "--interior-border", "-1")):
    r = compare_ext(p, "f64", q, "f64", *extra, expect=2)
    t.check(r.returncode == 2, f"uso inválido de --interior-border ({' '.join(extra)}): código 2")

ref_cube[13], cand_cube[13] = 0, -0.125
p = write("zero_interior_ref.bin", ref_cube, "d")
q = write("zero_interior_cand.bin", cand_cube, "d")
c = compare_ext(p, "f64", q, "f64", "--shape", "3,3,3", "--interior-border", "1")
t.check(c["relative_l2_error_interior"] is None and c["rmse_interior"] == 0.125
        and c["mean_signed_error_interior"] == -0.125 and c["mean_signed_error"] < 0,
        "DEC-050: referência interna nula, com RMSE e sinal preservados")
cand_cube[13] = float("nan")
q = write("nan_interior_cand.bin", cand_cube, "d")
c = compare_ext(p, "f64", q, "f64", "--shape", "3,3,3", "--interior-border", "1")
t.check(c["n_compared_interior"] == 0 and c["nonfinite_candidate"] == 1
        and c["rmse_interior"] is None and c["mean_signed_error_interior"] is None,
        "DEC-050: nenhum ponto interno finito dá RMSE ausente")

# 7b. amplitude e correlação (X2, DEC-095): candidato = 2 × referência tem razão de amplitude 2 e correlação 1; um
# candidato ortogonal tem correlação 0; e o L2 relativo se decompõe em (A - 1)² + 2 A (1 - ρ).
base = [1.0, -2.0, 3.0, 0.5]
p = write("amp_ref.bin", base, "d")
q = write("amp_double.bin", [2 * x for x in base], "d")
c = t.compare(p, "f64", q, "f64")
t.check(c["amplitude_ratio"] == 2.0 and c["correlation"] == 1.0 and
        math.isclose(c["candidate_l2_norm"], 2 * math.sqrt(math.fsum(x * x for x in base)), rel_tol=1e-15),
        "candidato 2 × referência: amplitude 2, correlação 1")
q = write("amp_orthogonal.bin", [2.0, 1.0, 0.0, 0.0], "d")
c = t.compare(p, "f64", q, "f64")
t.check(c["correlation"] == 0.0 and math.isclose(c["amplitude_ratio"], math.sqrt(5 / 14.25), rel_tol=1e-15),
        "candidato ortogonal: correlação 0")
q = write("amp_generic.bin", [1.1, -1.7, 2.6, 0.9], "d")
c = t.compare(p, "f64", q, "f64")
a, rho = c["amplitude_ratio"], c["correlation"]
t.check(math.isclose(c["relative_l2_error"] ** 2, (a - 1) ** 2 + 2 * a * (1 - rho), rel_tol=1e-12),
        "L2 relativo² = (A - 1)² + 2 A (1 - ρ)")
cube = [0.0] * 27
cube[13] = 2.0
cube[0] = 5.0
p = write("amp_cube_ref.bin", cube, "d")
q = write("amp_cube_cand.bin", [x * (0.5 if i == 13 else 1.0) for i, x in enumerate(cube)], "d")
c = compare_ext(p, "f64", q, "f64", "--shape", "3,3,3", "--interior-border", "1")
t.check(c["amplitude_ratio_interior"] == 0.5 and c["correlation_interior"] == 1.0 and
        c["candidate_l2_norm_interior"] == 1.0, "domínio físico: amplitude e correlação só do ponto interior")
p = write("amp_zero_ref.bin", [0.0, 0.0], "d")
q = write("amp_zero_cand.bin", [1.0, 0.0], "d")
c = t.compare(p, "f64", q, "f64")
t.check(c["amplitude_ratio"] is None and c["correlation"] is None, "referência nula: amplitude e correlação null")

# 8. nada comparado (todos os elementos não finitos): as métricas de erro são null, não 0 (DEC-041, M6)
p = write("all_nan_ref.bin", [1.0, 2.0], "f")
q = write("all_nan_cand.bin", [float("nan"), float("inf")], "f")
c = t.compare(p, "f32", q, "f32")
t.check(c["n_compared"] == 0 and c["max_abs_error"] is None and c["rmse"] is None and c["mean_abs_error"] is None,
        "nada comparado: max_abs_error, rmse e mean_abs_error null")
t.finish()
