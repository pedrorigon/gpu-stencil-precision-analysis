"""compute-sanitizer no Fletcher de applications/fletcher/: acessos inválidos (memcheck), leituras não inicializadas
(initcheck), conflitos na memória compartilhada (racecheck) e barreiras (synccheck), em malhas múltiplas e não
múltiplas do bloco, incluindo a extração de um instantâneo (WRITE_DATA=1).
1. Política Fp32 (controle), modo do original: as quatro ferramentas nas duas malhas.
2. Demais políticas (DEC-004): os kernels mudam com os tipos, inclusive o ladrilho na memória compartilhada; as
   quatro ferramentas na malha não múltipla do bloco, no modo instrumentado (aquecimento, região medida com
   receptores, estado final no tipo nativo; DEC-019).
Pulado (código 77) se compute-sanitizer não estiver disponível no toolkit usado no build.
"""
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test  # noqa: E402

t = Test("test_fletcher_sanitizer")
cs = os.path.join(os.environ.get("CUDA_BIN_DIR", ""), "compute-sanitizer")
cs = cs if os.access(cs, os.X_OK) else shutil.which("compute-sanitizer")
if not cs:
    print("SKIP: compute-sanitizer indisponível")
    sys.exit(77)
EXE = os.path.join(t.build, "fletcher", "fletcher_CUDA")
CLEAN = re.compile(r"ERROR SUMMARY: 0 errors|RACECHECK SUMMARY: 0 hazards displayed \(0 errors, 0 warnings\)")
TOOLS = ("memcheck", "initcheck", "racecheck", "synccheck")
# (nx, ny, nz, absorção, bloco x, bloco y); 11 passos: o instantâneo de t = 0,01 s é extraído
for tool in TOOLS:
    for nx, ny, nz, absorb, bx, by in ((24, 24, 24, 4, 32, 8), (21, 13, 11, 2, 16, 16)):
        tag = f"{tool}-{nx}x{ny}x{nz}-b{bx}x{by}"
        out = os.path.join(t.out, tag)
        os.makedirs(out)
        p = t.run([cs, "--tool", tool, "--error-exitcode", 9, EXE, "TTI", nx, ny, nz, absorb,
                   12.5, 12.5, 12.5, 0.001, 0.011, bx, by, 1, 1], expect=None, cwd=out)
        t.check(p.returncode == 0 and CLEAN.search(p.stdout) is not None, f"{tag}: código {p.returncode}")
        dump = os.path.join(out, "TTI.rsf@")
        if os.path.exists(dump):
            os.remove(dump)

for build in ("fletcher_fp64", "fletcher_fp16s", "fletcher_bf16s", "fletcher_bf16", "fletcher_fp8e4m3s", "fletcher_fp8e5m2s",
              "fletcher_fp32mbf16", "fletcher_fp16smbf16", "fletcher_bf16smbf16", "fletcher_fp16ssr", "fletcher_bf16ssr",
              "fletcher_fp8e4m3zsr", "fletcher_fp5e2m2zsr", "fletcher_q32", "fletcher_q8sr", "fletcher_dw32",
              "fletcher_exmyi", "fletcher_fp64i"):
    for tool in TOOLS:
        tag = f"{build}-{tool}"
        out = os.path.join(t.out, tag)
        exe = os.path.join(t.build, build, "fletcher_CUDA")
        p = t.run([cs, "--tool", tool, "--error-exitcode", 9, exe, "TTI", 21, 13, 11, 2, 12.5, 12.5, 12.5, 0.001,
                   0.011, 16, 16, "--output-dir", out, "--mode", "validate", "--nvml-interval-ms", 0,
                   "--warmup-ms", 1, "--receivers", "14,10,9;3,3,3"], expect=None)
        state = os.path.join(out, "final_state.bin")
        t.check(p.returncode == 0 and CLEAN.search(p.stdout) is not None and os.path.exists(state)
                and os.path.getsize(state) > 0, f"{tag}: código {p.returncode}")
t.finish()
