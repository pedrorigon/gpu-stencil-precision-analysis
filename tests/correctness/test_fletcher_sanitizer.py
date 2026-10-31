"""compute-sanitizer no Fletcher de src/fletcher/: acessos inválidos (memcheck), leituras não inicializadas
(initcheck), conflitos na memória compartilhada (racecheck) e barreiras (synccheck), em malhas múltiplas e não
múltiplas do bloco, incluindo a extração de um instantâneo (WRITE_DATA=1).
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
# (nx, ny, nz, absorção, bloco x, bloco y); 11 passos: o instantâneo de t = 0,01 s é extraído
for tool in ("memcheck", "initcheck", "racecheck", "synccheck"):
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
t.finish()
