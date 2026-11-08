"""Modo instrumentado do Fletcher: cópias periódicas do instantâneo (DEC-019) e memória (DEC-027).

1. Sem opção, a região medida não tem as cópias periódicas do instantâneo para o host (corresponde ao t_propagate
   do original). Com --snapshot-copies, elas seguem o laço original: a cada 0,01 s simulado, também com
   WRITE_DATA=0, com o número de cópias dado pela mesma aritmética em float do original, n × 4 bytes cada, e o
   estado final idêntico bit a bit ao da execução sem cópias (a extração não altera os campos). O aquecimento por
   tempo roda sobre os próprios campos, sem memória extra, e também não altera o estado final.
2. Memória por política: alocada no dispositivo (10 coeficientes, 2 campos p e q, buffer de saída), memória de host
   fixada (n × 4 B), modelo no host (float e, se o tipo do modelo não for float, também convertido), pico residente
   do processo e tráfego mínimo por ponto atualizado (6 × campo + 10 × modelo bytes).
3. Amostras do campo (--state-every; DEC-029): só em validate, sem alterar o estado final, nos passos pedidos, com o
   tamanho do descritor, e com os planos e o volume da última amostra iguais aos pontos do estado final.
"""
import json
import math
import os
import struct
import sys
from array import array

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes  # noqa: E402

t = Test("test_fletcher_modes")
BYTES = {"fp64": 8, "fp32": 4, "fp16": 2, "bf16": 2, "fp8-e4m3": 1, "fp8-e5m2": 1, "fp7-e3m3": 1, "fp6-e2m3": 1, "fp6-e3m2": 1, "fp5-e2m2": 1,
         "fp5-e3m1": 1, "fp4-e2m1": 1, "q32": 4, "q16": 2, "q12": 2, "q8": 1, "q6": 1, "q5": 1, "q4": 1, "dw32": 8}


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def original_loop(dt, tmax, dt_output=0.01):
    """Passos e cópias do laço original (main.cpp e model.cpp), com a mesma aritmética em float."""
    dt, tmax, out = f32(dt), f32(tmax), f32(dt_output)
    steps = int(math.ceil(f32(tmax / dt)))
    n_out, t_out, copies = 1, out, 0
    for it in range(1, steps + 1):
        if f32(it * dt) >= t_out:
            copies += 1
            n_out += 1
            t_out = f32(n_out * out)
    return steps, copies


def run(build, tag, *extra):
    out = os.path.join(t.out, tag)
    t.run([os.path.join(t.build, build, "fletcher_CUDA"), "TTI", 32, 32, 32, 4, 12.5, 12.5, 12.5, 0.001, 0.05, 32, 8,
           "--output-dir", out, "--nvml-interval-ms", 0, *extra])
    with open(os.path.join(out, "result.json")) as f:
        r = json.load(f)
    r["_dir"] = out
    return r


# 1. Cópias periódicas do instantâneo
steps, copies = original_loop(0.001, 0.05)
a = run("fletcher", "plain")
b = run("fletcher", "snapshots", "--snapshot-copies")
n = a["config"]["cells"]
t.check(a["timing"]["snapshot_count"] == 0 and a["config"]["snapshot_copies"] is False
        and a["timing"]["kernel_launches"] == 2 * steps,
        "sem --snapshot-copies: nenhuma cópia periódica na região medida")
bt = b["timing"]
t.check(b["config"]["steps"] == steps and bt["snapshot_count"] == copies and bt["snapshot_d2h_bytes"] == copies * n * 4
        and bt["snapshot_d2h_s"] > 0 and bt["kernel_launches"] == 2 * steps + copies,
        f"--snapshot-copies: {copies} cópias em {steps} passos, como o laço original ({copies * n * 4} bytes)")
t.check(same_bytes(os.path.join(a["_dir"], "final_state.bin"), os.path.join(b["_dir"], "final_state.bin")),
        "estado final idêntico bit a bit com e sem as cópias periódicas")

# Aquecimento por tempo (DEC-020) sobre os próprios campos, zerados de novo ao fim: mesmo estado final
w = run("fletcher", "warmup", "--warmup-ms", 50)
t.check(w["timing"]["warmup_load_launches"] > 0 and w["memory"]["app_device_bytes"] == a["memory"]["app_device_bytes"]
        and same_bytes(os.path.join(a["_dir"], "final_state.bin"), os.path.join(w["_dir"], "final_state.bin")),
        f"aquecimento de 50 ms ({w['timing']['warmup_load_launches']} lançamentos) sem memória extra e com estado final "
        "idêntico bit a bit")

# 2. Memória e tráfego mínimo por política
for build, field, model in (("fletcher_fp64", "fp64", "fp64"), ("fletcher", "fp32", "fp32"),
                            ("fletcher_fp16s", "fp16", "fp32"), ("fletcher_bf16s", "bf16", "fp32"),
                            ("fletcher_bf16", "bf16", "bf16"), ("fletcher_fp8e4m3s", "fp8-e4m3", "fp32"),
                            ("fletcher_fp8e5m2s", "fp8-e5m2", "fp32"), ("fletcher_fp32mbf16", "fp32", "bf16"),
                            ("fletcher_fp16smbf16", "fp16", "bf16"), ("fletcher_bf16smbf16", "bf16", "bf16"),
                            ("fletcher_fp16ssr", "fp16", "fp32"), ("fletcher_bf16ssr", "bf16", "fp32"),
                            ("fletcher_fp8e4m3z", "fp8-e4m3", "fp32"), ("fletcher_fp5e2m2zsr", "fp5-e2m2", "fp32"),
                            ("fletcher_q32", "q32", "fp32"), ("fletcher_q16sr", "q16", "fp32"), ("fletcher_q4sr", "q4", "fp32"),
                            ("fletcher_dw32", "dw32", "fp32")):
    r = run(build, f"mem-{build}")
    m, cfg = r["memory"], r["config"]
    n, fb, mb = cfg["cells"], BYTES[field], BYTES[model]
    t.check(cfg["precision_storage"] == field and cfg["precision_model"] == model
            and m["app_device_bytes"] == 10 * n * mb + 4 * n * fb + 4 * n
            and m["host_pinned_bytes"] == 4 * n
            and m["host_model_bytes"] == 10 * n * (4 + (0 if model == "fp32" else mb))
            and m["min_bytes_per_update"] == 6 * fb + 10 * mb
            and m["host_rss_peak_bytes"] > m["host_model_bytes"],
            f"{cfg['precision']}: {m['app_device_bytes'] / n:.0f} B por ponto no dispositivo, tráfego mínimo de "
            f"{6 * fb + 10 * mb} B por ponto atualizado, pico residente {m['host_rss_peak_bytes'] >> 20} MiB")

# 3. Amostras do campo
t.run([os.path.join(t.build, "fletcher", "fletcher_CUDA"), "TTI", 32, 32, 32, 4, 12.5, 12.5, 12.5, 0.001, 0.05, 32, 8,
       "--output-dir", os.path.join(t.out, "state-benchmark"), "--nvml-interval-ms", 0, "--state-every", 10], expect=2)
t.check(True, "--state-every recusado fora de --mode validate")
for build, dtype, code in (("fletcher", "f32", "f"), ("fletcher_fp64", "f64", "d"), ("fletcher_dw32", "f64", "d"),
                           ("fletcher_q16", "f32", "f")):
    plain = run(build, f"state-plain-{build}", "--mode", "validate")
    sampled = run(build, f"state-{build}", "--mode", "validate", "--state-every", 10, "--state-stride", 3)
    final = os.path.join(sampled["_dir"], "final_state.bin")
    t.check(same_bytes(os.path.join(plain["_dir"], "final_state.bin"), final), f"{build}: amostras não alteram o estado final")
    with open(os.path.join(sampled["_dir"], "states", "manifest.json")) as f:
        m = json.load(f)
    nx, ny, nz, st = m["nx"], m["ny"], m["nz"], m["stride"]
    t.check(m["dtype"] == dtype and m["steps"] == list(range(10, 51, 10)) and sampled["config"]["timing_comparable"] is False,
            f"{build}: descritor com dtype {m['dtype']} e amostras nos passos {m['steps']}, tempos não comparáveis")
    full = array(code)
    with open(final, "rb") as f:
        full.frombytes(f.read())
    sample = array(code)
    with open(os.path.join(sampled["_dir"], "states", "step_00000050.bin"), "rb") as f:
        sample.frombytes(f.read())
    mx, my, mz = m["mx"], m["my"], m["mz"]
    t.check(len(sample) == nx * ny + nx * nz + ny * nz + mx * my * mz, f"{build}: tamanho da amostra confere com o descritor")
    cfg = sampled["config"]
    first = (cfg["sx"] - nx) // 2
    px, py, pz = first + m["source_x"], first + m["source_y"], first + m["source_z"]
    idx = lambda x, y, z: (z * cfg["sy"] + y) * cfg["sx"] + x  # noqa: E731
    ok = all(sample[y * nx + x] == full[idx(first + x, first + y, pz)] for y in range(ny) for x in range(nx))
    off = nx * ny
    ok = ok and all(sample[off + z * nx + x] == full[idx(first + x, py, first + z)] for z in range(nz) for x in range(nx))
    off += nx * nz
    ok = ok and all(sample[off + z * ny + y] == full[idx(px, first + y, first + z)] for z in range(nz) for y in range(ny))
    off += ny * nz
    ok = ok and all(sample[off + (k * my + j) * mx + i] == full[idx(first + i * st, first + j * st, first + k * st)]
                    for k in range(mz) for j in range(my) for i in range(mx))
    t.check(ok, f"{build}: planos e volume da última amostra iguais aos pontos do estado final")
t.finish()
