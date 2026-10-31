"""Verificações do HotSpot3D independentes da referência CPU (docs/05 §5.1-5.2).

A atualização de cada célula é T' = cc*T + cw*W + ce*E + cs*S + cn*N + cb*B + ct*Tp + sdc*p + ct*amb,
com vizinho fora do domínio = a própria célula (fluxo nulo nas faces).

(a) Campo uniforme: com T0 e p uniformes, toda célula vê os mesmos operandos, logo o campo permanece
    EXATAMENTE uniforme (max == min) — falha se algum contorno ler memória errada. A solução exata da
    recorrência T_{k+1} = s*T_k + q, com s = cc + 2ce + 2cn + 2ct e q = sdc*p + ct*amb calculados em
    aritmética racional a partir dos coeficientes armazenados (result.json), deve coincidir com a GPU
    até o erro de arredondamento: |erro| <= 10 * passos * u * max|T| (9 operações por passo, mapa
    não expansivo). Distingue `passos` de `passos-1`: a diferença entre passos consecutivos
    (~ct*|T-T*|) é muito maior que o limite.
(b) Balanço global: somando a atualização sobre todas as células, os fluxos internos se cancelam aos
    pares e as faces com fluxo nulo não contribuem, logo
        sum(T_{k+1}) = s*sum(T_k) + sdc*sum(p) + N*ct*amb   (exato em aritmética real).
    Com somas exatas (math.fsum) o resíduo deve ser <= 10 * u * sum|T_{k+1}|.
"""
import math
import os
import sys
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import DTYPE, U, Test, read_array  # noqa: E402

t = Test("test_hotspot3d_analytic")


def coeffs(r):
    P = {k: Fraction(r["params"][k]) for k in ("cc", "ce", "cn", "ct", "stepDivCap")}
    s = P["cc"] + 2 * P["ce"] + 2 * P["cn"] + 2 * P["ct"]
    return P, s


# (a) campo uniforme — inclui ponto fixo T0 = amb, p = 0
cases = [(80.0, 0.0), (100.0, 0.0), (330.0, 0.5)]
for precision in ("fp32", "fp64"):
    dt = DTYPE[precision]
    for nx, ny, nz in [(64, 4, 2), (67, 35, 5)]:
        for t0, pw in cases:
            for steps in (1, 2, 3, 10, 50):
                r = t.hotspot(f"uniform-{precision}-{nx}x{ny}x{nz}-{t0}-{pw}-{steps}", "--precision", precision,
                              "--nx", nx, "--ny", ny, "--nz", nz, "--steps", steps, "--input", "uniform",
                              "--t0", t0, "--power-value", pw)
                P, s = coeffs(r)
                amb = Fraction(80)
                # entradas como armazenadas em T (t0 e pw são exatamente representáveis em fp32 e fp64)
                q = P["stepDivCap"] * Fraction(pw) + P["ct"] * amb
                exact = Fraction(t0)
                exact_prev = None
                for _ in range(steps):
                    exact_prev, exact = exact, s * exact + q
                out = r["output"]
                tag = f"{precision} {nx}x{ny}x{nz} T0={t0} p={pw} passos={steps}"
                t.check(out["min"] == out["max"], f"campo permanece uniforme: {tag}")
                err = abs(Fraction(out["max"]) - exact)
                bound = Fraction(10 * steps * U[dt] * max(t0, float(exact)))
                t.check(err <= bound, f"solução exata da recorrência, erro {float(err):.3e} <= {float(bound):.3e}: {tag}")
                # Só é decidível se os estados k e k-1 estiverem a mais de 2 limites de distância.
                if exact_prev is not None and abs(exact - exact_prev) > 2 * bound:
                    t.check(abs(Fraction(out["max"]) - exact_prev) > bound,
                            f"distingue passos de passos-1 (|T_k - T_k-1| = {float(abs(exact - exact_prev)):.3e}): {tag}")

# (b) balanço global com checkpoints a cada passo
for precision in ("fp32", "fp64"):
    dt = DTYPE[precision]
    for nx, ny, nz in [(64, 4, 2), (67, 35, 5), (128, 64, 8)]:
        steps = 6
        r = t.hotspot(f"balance-{precision}-{nx}x{ny}x{nz}", "--precision", precision, "--nx", nx, "--ny", ny,
                      "--nz", nz, "--steps", steps, "--seed", 3, "--mode", "validate", "--checkpoint-every", 1,
                      "--save-inputs")
        P, s = coeffs(r)
        d = r["_dir"]
        power = read_array(os.path.join(d, "input_power.bin"), dt)
        n = len(power)
        sum_p = Fraction(math.fsum(power))
        prev = read_array(os.path.join(d, "checkpoints", "step_00000000.bin"), dt)
        t.check(prev.tobytes() == read_array(os.path.join(d, "initial_state.bin"), dt).tobytes(),
                f"checkpoint 0 == estado inicial (ida e volta H2D/D2H): {precision} {nx}x{ny}x{nz}")
        worst = 0.0
        ok = True
        for k in range(1, steps + 1):
            cur = read_array(os.path.join(d, "checkpoints", f"step_{k:08d}.bin"), dt)
            lhs = Fraction(math.fsum(cur))
            rhs = s * Fraction(math.fsum(prev)) + P["stepDivCap"] * sum_p + n * P["ct"] * Fraction(80)
            scale = math.fsum(abs(v) for v in cur)
            rel = float(abs(lhs - rhs)) / scale
            worst = max(worst, rel)
            ok = ok and rel <= 10 * U[dt]
            prev = cur
        t.check(ok, f"balanço global por passo, pior resíduo relativo {worst:.3e} <= {10 * U[dt]:.3e}: "
                    f"{precision} {nx}x{ny}x{nz}")
t.finish()
