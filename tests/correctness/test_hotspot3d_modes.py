"""Contrato de execução do HotSpot3D adaptado (docs/05 §1, §5.3).

1. Equivalência numérica entre modos: benchmark, validate (com checkpoints), benchmark com eventos por
   passo e benchmark com aquecimento por tempo (DEC-020) produzem estados finais idênticos bit a bit; duas
   execuções idênticas também (determinismo).
2. Campos obrigatórios de result.json presentes, com unidades coerentes (tempos > 0, bytes corretos).
3. Falhas são detectadas e registradas com código de saída próprio: uso inválido (2), entrada
   inexistente (4), pré-condição de estabilidade (6) — sem produzir status "ok".
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes  # noqa: E402

t = Test("test_hotspot3d_modes")
for precision, esize in (("fp32", 4), ("fp64", 8)):
    base = ["--precision", precision, "--nx", 130, "--ny", 66, "--nz", 6, "--steps", 25, "--seed", 11]
    a = t.hotspot(f"bench-a-{precision}", *base)
    b = t.hotspot(f"bench-b-{precision}", *base)
    v = t.hotspot(f"validate-{precision}", *base, "--mode", "validate", "--checkpoint-every", 10)
    e = t.hotspot(f"events-{precision}", *base, "--per-step-events")
    w = t.hotspot(f"warmup-{precision}", *base, "--warmup-ms", 50)
    fa = os.path.join(a["_dir"], "final_state.bin")
    t.check(same_bytes(fa, os.path.join(b["_dir"], "final_state.bin")), f"determinismo benchmark x benchmark ({precision})")
    t.check(same_bytes(fa, os.path.join(v["_dir"], "final_state.bin")), f"benchmark == validate bit a bit ({precision})")
    t.check(same_bytes(fa, os.path.join(e["_dir"], "final_state.bin")), f"benchmark == per-step-events bit a bit ({precision})")
    t.check(same_bytes(fa, os.path.join(w["_dir"], "final_state.bin")), f"benchmark == aquecimento por tempo bit a bit ({precision})")
    t.check(w["config"]["warmup_ms"] == 50 and w["timing"]["warmup_load_s"] >= 0.05 and w["timing"]["warmup_load_launches"] >= 1
            and a["timing"]["warmup_load_s"] == 0 and a["timing"]["warmup_load_launches"] == 0,
            f"aquecimento por tempo registrado e fora da região medida ({precision})")
    t.check(same_bytes(fa, os.path.join(v["_dir"], "checkpoints", "step_00000025.bin")),
            f"checkpoint final == estado final ({precision})")
    t.check(v["output"]["checkpoint_steps"] == [0, 10, 20, 25], f"checkpoints 0,10,20,25 ({precision})")
    t.check(a["config"]["timing_comparable"] and not v["config"]["timing_comparable"],
            f"validate marcado como não comparável em tempo ({precision})")
    tm = a["timing"]
    n = 130 * 66 * 6
    t.check(all(tm[k] > 0 for k in ("time_total_s", "alloc_s", "h2d_s", "kernel_region_s", "d2h_s", "free_s")),
            f"janelas de tempo positivas ({precision})")
    t.check(tm["time_total_s"] >= tm["kernel_region_host_s"] and tm["kernel_region_host_s"] >= 0.9 * tm["kernel_region_s"],
            f"aninhamento das janelas: total >= laço(host) ~>= laço(eventos) ({precision})")
    t.check(tm["h2d_bytes"] == 2 * n * esize and tm["d2h_bytes"] == n * esize and a["memory"]["app_device_bytes"] == 3 * n * esize,
            f"bytes de transferência e alocação ({precision})")
    t.check(tm["kernel_sum_s"] is None and e["timing"]["kernel_sum_s"] > 0 and len(e["timing"]["per_step_s"]) == 25,
            f"kernel_sum_s apenas com --per-step-events ({precision})")
    t.check(a["config"]["cell_updates"] == n * 25 and a["config"]["precision_storage"] == precision,
            f"metadados de trabalho e precisão ({precision})")
    t.check(a["build"]["git_commit"] != "" and a["device"]["uuid"].startswith("GPU-"), f"proveniência registrada ({precision})")

# Falhas detectadas e registradas
r = t.run([t.exe("hotspot3d"), "--precision", "fp16", "--nx", 8, "--ny", 8, "--nz", 2, "--steps", 1,
           "--output-dir", os.path.join(t.out, "bad-precision")], expect=None)
t.check(r.returncode == 2, "precisão não implementada -> código 2")
r = t.hotspot("missing-file", "--precision", "fp32", "--nx", 64, "--ny", 64, "--nz", 8, "--steps", 1, "--input",
              "rodinia", "--temp-file", "/nao/existe", "--power-file", "/nao/existe", expect=4)
t.check(r["status"] == "io_error", "arquivo de entrada inexistente -> status io_error, código 4")
# nx = ny = 2048: 4*ce ~ 2,2 > 1 => cc < 0 (ver DEC-006)
r = t.hotspot("unstable", "--precision", "fp32", "--nx", 2048, "--ny", 2048, "--nz", 2, "--steps", 1, expect=6)
t.check(r["status"] == "precondition_failed", "malha com cc < 0 recusada -> status precondition_failed, código 6")
t.finish()
