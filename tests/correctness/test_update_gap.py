"""Perda das atualizações contra |δ|/gap nas escritas dos formatos lógicos (diagnóstico da H1 do X2, docs/11).

Com --diagnostics, cada escrita num formato lógico escolhido na execução entra num histograma de log2(|δ|/gap), com
δ = valor antes da escrita - valor corrente e gap = distância do valor corrente ao vizinho representável no sentido de
δ. Verificações, no HotSpot3D (exmyd: estado e incremento) e no Fletcher (exmy: estado; exmyi: estado e incremento):
1. RN: toda tentativa com |δ|/gap < 1/2 se perde e nenhuma com |δ|/gap >= 1; a faixa [1/2, 1) só perde empates; a
   previsão RN é a soma das faixas abaixo de 1/2; as perdas mais as saturações são as atualizações arredondadas de
   volta que os contadores já registram.
2. SR: nenhuma perda com |δ|/gap >= 1, e o total de perdas fica perto da soma de 1 - |δ|/gap (até 6 desvios-padrão).
3. O diagnóstico não muda o estado: o final é o mesmo, byte a byte, com e sem --diagnostics.
4. Fora dos formatos lógicos (fp32, fp16s), os campos não têm histograma.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes  # noqa: E402

t = Test("test_update_gap")
GRID = ["TTI", 24, 20, 18, 4, 12.5, 12.5, 12.5, .001, .08, 32, 8]
SMALL = ["--nx", 19, "--ny", 17, "--nz", 7, "--steps", 13, "--rounding-seed", 7]
HALF, ONE = 12, 13  # faixas de [2^-1, 2^0) e de [2^0, 2^1)


def fletcher(policy, tag, *extra):
    out = os.path.join(t.out, tag)
    binary = "fletcher" if policy == "fp32" else "fletcher_" + policy
    t.run([t.exe(binary + "/fletcher_CUDA"), *GRID, "--output-dir", out, "--mode", "validate", "--save-q",
           "--nvml-interval-ms", 0, "--rounding-seed", 7, *extra])
    with open(os.path.join(out, "result.json")) as f:
        r = json.load(f)
    r["_dir"] = out
    return r


def hotspot(tag, *extra):
    return t.hotspot(tag, "--precision", "exmyd", *SMALL, "--cpu-check", "--mode", "validate", *extra,
                     exe="hotspot3d_nofma")


def histogram(r, field, what):
    counts = r["numerical_diagnostics"][field]
    g = counts.get("update_gap")
    ok = g is not None and len(g["log2_edges"]) == 17 and len(g["attempts"]) == len(g["lost"]) == 18
    t.check(ok and sum(g["attempts"]) > 0, f"{what}: histograma de {field} com {sum(g['attempts']) if ok else 0} tentativas")
    return counts, g if ok else None


def nearest(r, field, what):
    counts, g = histogram(r, field, what)
    if g is None:
        return
    a, lost = g["attempts"], g["lost"]
    print(what, field, "tentativas", a, "perdas", lost, "saturadas", g["saturated"])
    t.check(all(lost[b] == a[b] for b in range(HALF)), f"{what} RN: {field} perde tudo abaixo de |δ|/gap = 1/2")
    t.check(all(lost[b] == 0 for b in range(ONE, 18)), f"{what} RN: {field} não perde nada com |δ|/gap >= 1")
    t.check(lost[HALF] <= a[HALF], f"{what} RN: {field} só perde empates em [1/2, 1)")
    t.check(g["predicted_lost_nearest"] == sum(a[:HALF]), f"{what} RN: previsão de {field} = faixas abaixo de 1/2")
    t.check(counts["nonzero_update_rounded_away"] == sum(lost) + g["saturated"],
            f"{what} RN: perdas + saturações de {field} = atualizações arredondadas de volta")


def stochastic(r, field, what):
    counts, g = histogram(r, field, what)
    if g is None:
        return
    a, lost, expected = g["attempts"], g["lost"], g["expected_lost_stochastic"]
    print(what, field, "perdas", sum(lost), "esperadas", round(expected, 1), "tentativas", sum(a))
    t.check(all(lost[b] == 0 for b in range(ONE, 18)), f"{what} SR: {field} não perde nada com |δ|/gap >= 1")
    t.check(abs(sum(lost) - expected) <= 6 * math.sqrt(expected) + 6,
            f"{what} SR: perdas de {field} ({sum(lost)}) perto da soma de 1 - |δ|/gap ({expected:.1f})")
    t.check(counts["nonzero_update_rounded_away"] == sum(lost) + g["saturated"],
            f"{what} SR: perdas + saturações de {field} = atualizações arredondadas de volta")


# --- HotSpot3D ------------------------------------------------------------------------------------------------------
for rounding in ("nearest", "stochastic"):
    fmt = ("--state-format", "e5m10", "--state-rounding", rounding)
    r = hotspot(f"h-e5m10-{rounding}-diag", *fmt, "--diagnostics")
    plain = hotspot(f"h-e5m10-{rounding}", *fmt)
    t.check(same_bytes(os.path.join(r["_dir"], "final_state.bin"), os.path.join(plain["_dir"], "final_state.bin"))
            and r["cpu_check"]["bitwise_equal"], f"exmyd E5M10 {rounding}: o diagnóstico não muda o estado")
    (nearest if rounding == "nearest" else stochastic)(r, "temperature", f"exmyd E5M10 {rounding}")
inc = hotspot("h-inc-e5m10-diag", "--increment-format", "e5m10", "--diagnostics")
nearest(inc, "increment", "exmyd incremento E5M10")
inc_sr = hotspot("h-inc-e5m10-sr-diag", "--increment-format", "e5m10", "--increment-rounding", "stochastic",
                 "--diagnostics")
stochastic(inc_sr, "increment", "exmyd incremento E5M10")

# --- Fletcher -------------------------------------------------------------------------------------------------------
for rounding in ("nearest", "stochastic"):
    fmt = ("--state-format", "e5m10", "--state-rounding", rounding)
    r = fletcher("exmy", f"f-e5m10-{rounding}-diag", *fmt, "--diagnostics")
    plain = fletcher("exmy", f"f-e5m10-{rounding}", *fmt)
    for name in ("final_state.bin", "final_state_q.bin"):
        t.check(same_bytes(os.path.join(r["_dir"], name), os.path.join(plain["_dir"], name)),
                f"exmy E5M10 {rounding}: o diagnóstico não muda {name}")
    for field in ("p", "q"):
        (nearest if rounding == "nearest" else stochastic)(r, field, f"exmy E5M10 {rounding}")
both = fletcher("exmyi", "f-exmyi-diag", "--state-format", "e8m7", "--state-rounding", "stochastic",
                "--increment-format", "e8m10", "--diagnostics")
for field in ("p", "q"):
    stochastic(both, field, "exmyi estado E8M7")
for field in ("increment_p", "increment_q"):
    nearest(both, field, "exmyi incremento E8M10")

# --- Fora dos formatos lógicos -------------------------------------------------------------------------------------
for policy in ("fp32", "fp16s"):
    r = fletcher(policy, f"f-{policy}-diag", "--diagnostics")
    t.check(all("update_gap" not in r["numerical_diagnostics"][f] for f in ("p", "q")),
            f"{policy}: sem histograma de |δ|/gap")
t.finish()
