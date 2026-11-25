"""Regressão DEC-003: troca de buffers e cópia final no HotSpot3D original (Rodinia 3.1, opt1.cu:85-96).

Hipótese: após o laço, a troca tIn_d <-> tOut_d deixa o último estado em tIn_d, mas o original copia
tOut_d, devolvendo o estado do passo n-1. Já a referência CPU do original (computeTempCPU) troca ponteiros
locais, e o buffer `answer` contém T_n para n ímpar e T_{n-1} para n par — por isso a "Accuracy" impressa
pelo original só parece correta para n par (o caso padrão do Rodinia é n=100).

Verificações (original executado via harness, que inclui 3D.cu/opt1.cu sem modificação):
  1. original_gpu(n) == adaptado_fp32(n-1), bit a bit  -> o original devolve T_{n-1} e a adaptação
     preserva exatamente a aritmética do original;
  2. original_gpu(n) != adaptado_fp32(n) para n >= 1   -> falta o último passo;
  3. original_gpu(1) == entrada                         -> com 1 passo o original devolve a própria entrada;
  4. CPU do original: n ímpar ~ T_n, n par ~ T_{n-1} (ordem de operações diferente: limite 4*n ulp);
  5. "Accuracy" impressa pelo binário original: grande para n ímpar, pequena para n par.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import RODINIA_DATA, Test, same_bytes  # noqa: E402

t = Test("test_rodinia_buffer_swap")
datasets = [(64, 8)]
if os.path.exists(os.path.join(RODINIA_DATA, "temp_512x8")):
    datasets.append((512, 8))
else:
    print("aviso: dados 512x8 ausentes (applications/third_party/verify_sources.sh --fetch-missing); usando só 64x8")

for size, layers in datasets:
    pfile = os.path.join(RODINIA_DATA, f"power_{size}x{layers}")
    tfile = os.path.join(RODINIA_DATA, f"temp_{size}x{layers}")
    common = ["--precision", "fp32", "--nx", size, "--ny", size, "--nz", layers, "--input", "rodinia",
              "--temp-file", tfile, "--power-file", pfile]
    adapted = {}

    def adapted_state(steps):
        if steps not in adapted:
            r = t.hotspot(f"adapted-{size}x{layers}-{steps}", *common, "--steps", steps)
            adapted[steps] = os.path.join(r["_dir"], "final_state.bin")
        return adapted[steps]

    for n in (1, 2, 3, 4, 7, 100):
        tag = f"{size}x{size}x{layers} n={n}"
        gpu = os.path.join(t.out, f"orig-gpu-{size}x{layers}-{n}.bin")
        cpu = os.path.join(t.out, f"orig-cpu-{size}x{layers}-{n}.bin")
        t.run([t.exe("rodinia_hotspot3d_harness"), size, layers, n, pfile, tfile, gpu, cpu])
        t.check(same_bytes(gpu, adapted_state(n - 1)), f"original_gpu(n) == adaptado(n-1) bit a bit: {tag}")
        t.check(not same_bytes(gpu, adapted_state(n)), f"original_gpu(n) != adaptado(n): {tag}")
        if n == 1:
            t.check(same_bytes(gpu, adapted_state(0)), f"original_gpu(1) == entrada: {tag}")
        expected, other = (n, n - 1) if n % 2 == 1 else (n - 1, n)
        c_exp = t.compare(adapted_state(expected), "f32", cpu, "f32")
        c_oth = t.compare(adapted_state(other), "f32", cpu, "f32")
        t.check(c_exp["ulp_max"] <= 4 * n and c_oth["ulp_max"] > 4 * n,
                f"CPU do original ~ T_{expected} (max ulp {c_exp['ulp_max']}), não T_{other} "
                f"(max ulp {c_oth['ulp_max']}): {tag}")

    # Estados deste conjunto não são mais necessários (economia de disco: 512x512x8 ~ 8 MiB cada).
    for path in list(adapted.values()) + glob.glob(os.path.join(t.out, f"orig-*-{size}x{layers}-*.bin")):
        os.remove(path)

    # Binário original completo (flags do Makefile e otimizado): paridade da "Accuracy" impressa.
    # A saída texto do original não é usada aqui (vai para /dev/null).
    for exe in ("rodinia_hotspot3d_makefile_flags", "rodinia_hotspot3d_opt"):
        if size != 64 and exe.endswith("makefile_flags"):
            continue  # build de depuração (-G) é lento; o padrão já é demonstrado em 64x8
        for n in (1, 2, 3, 4):
            p = t.run([t.exe(exe), size, layers, n, pfile, tfile, os.devnull])
            acc = float(re.search(r"Accuracy:\s*(\S+)", p.stdout).group(1))
            ok = acc > 1e-2 if n % 2 == 1 else acc < 1e-3
            t.check(ok, f"{exe} {size}x{size}x{layers} n={n}: Accuracy={acc:.3e} "
                        f"({'grande' if n % 2 else 'pequena'} esperada)")
t.finish()
