"""Ausência de acessos inválidos e de leituras não inicializadas (compute-sanitizer memcheck/initcheck)
no HotSpot3D adaptado, em malhas divisíveis e não divisíveis pelo bloco e com nz mínimo (2).
Pulado (código 77) se compute-sanitizer não estiver disponível no toolkit usado no build.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test  # noqa: E402

t = Test("test_hotspot3d_sanitizer")
cs = os.path.join(os.environ.get("CUDA_BIN_DIR", ""), "compute-sanitizer")
cs = cs if os.access(cs, os.X_OK) else shutil.which("compute-sanitizer")
if not cs:
    print("SKIP: compute-sanitizer indisponível")
    sys.exit(77)
for tool in ("memcheck", "initcheck"):
    for precision in ("fp32", "fp64", "fp16", "bf16a32", "fp8e4m3s", "fp32dsr", "fp16dsr", "fp8e5m2dsr", "fp5e2m2dsr", "q32d", "q8dsr", "oz64"):
        for nx, ny, nz in ((96, 96, 8), (67, 35, 5), (64, 4, 2)):
            out = os.path.join(t.out, f"{tool}-{precision}-{nx}x{ny}x{nz}")
            p = t.run([cs, "--tool", tool, "--error-exitcode", 9, t.exe("hotspot3d"), "--precision", precision,
                       "--nx", nx, "--ny", ny, "--nz", nz, "--steps", 3, "--nvml-interval-ms", 0,
                       "--no-save-final", "--output-dir", out], expect=None)
            t.check(p.returncode == 0 and "ERROR SUMMARY: 0 errors" in p.stdout,
                    f"{tool} {precision} {nx}x{ny}x{nz}: código {p.returncode}")
t.finish()
