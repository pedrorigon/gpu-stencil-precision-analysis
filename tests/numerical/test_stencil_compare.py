"""Testes da ferramenta de métricas de acurácia stencil_compare (docs/05 §4, DEC-010).

Casos com resposta conhecida calculada independentemente em Python (frações exatas / math.fsum):
arrays idênticos; perturbação de k ulp num ponto; referência FP64 x candidato FP32 = float(ref);
valores não finitos; sinais opostos e zeros com sinal.
"""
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
t.finish()
