"""GPU x referência CPU do HotSpot3D adaptado (DEC-003, docs/05 §5.1).

1. Build sem FMA (hotspot3d_nofma): o kernel e a referência CPU fazem as mesmas operações IEEE na mesma
   ordem, logo os estados devem coincidir BIT A BIT. Cobre malhas divisíveis e não divisíveis pelo
   bloco 64x4, nx=1, ny=1, nz=2 (mínimo), passos 0..10 — índices, contornos, troca de buffers e contagem
   de passos.
2. Build de produção (FMA): a contração a*b+c muda apenas arredondamentos. Por passo, cada célula soma
   9 termos com somas parciais de magnitude <= |T|; a diferença por passo é <= ~8 x 0,5 ulp = 4 ulp.
   Como os pesos são não negativos e somam 1 - ct < 1 (cc >= 0), o erro não se amplifica:
   limite a priori = 4 * passos ulp (no formato do estado).
3. Estratégias mistas (DEC-004: armazenamento FP16/BF16/FP8 com escala, cálculo e acumulação FP32, FP16 ou
   BF16): a referência CPU emula cada operação em double e arredonda para o formato correspondente; sem FMA, o
   kernel misto deve coincidir BIT A BIT.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test  # noqa: E402

t = Test("test_hotspot3d_cpu_bitwise")
shapes = [(128, 8, 4), (67, 35, 5), (64, 4, 2), (65, 5, 3), (1, 7, 4), (70, 1, 3)]
steps_list = [0, 1, 2, 3, 10]
for precision in ("fp32", "fp64"):
    for nx, ny, nz in shapes:
        for steps in steps_list:
            tag = f"{precision} {nx}x{ny}x{nz} passos={steps}"
            args = ["--precision", precision, "--nx", nx, "--ny", ny, "--nz", nz, "--steps", steps,
                    "--seed", 7, "--cpu-check", "--no-save-final"]
            r = t.hotspot(f"nofma-{precision}-{nx}x{ny}x{nz}-{steps}", *args, exe="hotspot3d_nofma")
            t.check(r["cpu_check"]["bitwise_equal"] and r["output"]["nonfinite_count"] == 0,
                    f"sem FMA, bit a bit: {tag} (divergentes={r['cpu_check']['mismatch_count']})")
            r = t.hotspot(f"fma-{precision}-{nx}x{ny}x{nz}-{steps}", *args)
            bound = 4 * steps
            t.check(r["cpu_check"]["max_ulp_diff"] <= bound,
                    f"com FMA, max ulp {r['cpu_check']['max_ulp_diff']} <= {bound}: {tag}")
for precision in ("fp16s", "bf16s", "fp16", "fp16a32", "bf16", "bf16a32", "fp8e4m3s", "fp8e5m2s"):
    for nx, ny, nz in [(67, 35, 5), (64, 4, 2), (1, 7, 4)]:
        for steps in (0, 1, 3, 10):
            tag = f"{precision} {nx}x{ny}x{nz} passos={steps}"
            r = t.hotspot(f"nofma-{precision}-{nx}x{ny}x{nz}-{steps}", "--precision", precision, "--nx", nx, "--ny", ny,
                          "--nz", nz, "--steps", steps, "--seed", 7, "--cpu-check", "--no-save-final",
                          exe="hotspot3d_nofma")
            t.check(r["cpu_check"]["bitwise_equal"] and r["output"]["nonfinite_count"] == 0,
                    f"sem FMA, bit a bit: {tag} (divergentes={r['cpu_check']['mismatch_count']})")
t.finish()
