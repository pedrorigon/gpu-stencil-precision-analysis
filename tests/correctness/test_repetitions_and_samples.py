"""Repetições internas, checksum e amostras depois da região medida (DEC-041), nas duas aplicações.

1. --min-region-s repete a simulação do mesmo estado inicial até a soma dos tempos de kernel chegar ao mínimo: o estado
   final é idêntico bit a bit ao de uma execução sem repetição (também com grafo CUDA e arredondamento estocástico),
   kernel_region_s continua sendo a primeira repetição, kernel_time_per_sim_s é a mediana, o teto de repetições é
   respeitado e marcado, e time_total_s exclui as repetições extras.
2. O checksum do estado final é o mesmo na medição, no modo validate e nas repetições.
3. --post-sample-every grava, depois da região medida, as mesmas amostras do campo (bit a bit) que o modo validate com
   --state-every, e o checksum do estado final da simulação extra é igual ao da medição. No Fletcher, também o campo q.
4. Combinações sem sentido são uso inválido (código 2); result.json é gravado sem arquivo temporário sobrando.
"""
import glob
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from testlib import Test, same_bytes  # noqa: E402

t = Test("test_repetitions_and_samples")


def same_samples(a, b, name="states"):
    fa = sorted(os.path.basename(p) for p in glob.glob(os.path.join(a, name, "step_*.bin")))
    fb = sorted(os.path.basename(p) for p in glob.glob(os.path.join(b, name, "step_*.bin")))
    return bool(fa) and fa == fb and all(same_bytes(os.path.join(a, name, f), os.path.join(b, name, f)) for f in fa)


def repetitions_ok(r, label):
    tm = r["timing"]
    reps = tm["kernel_region_repetitions_s"]
    t.check(tm["repetitions"] == len(reps) > 1 and tm["kernel_region_total_s"] >= r["config"]["min_region_s"]
            and abs(tm["kernel_region_total_s"] - sum(reps)) <= 1e-9 * max(1.0, sum(reps)),
            f"repetições até a região mínima ({tm['repetitions']} repetições, {tm['kernel_region_total_s']:.3f} s; {label})")
    t.check(tm["kernel_region_s"] == reps[0] and tm["kernel_time_per_sim_s"] == statistics.median(reps)
            and tm["kernel_time_per_sim_min_s"] == min(reps) and tm["kernel_time_per_sim_max_s"] == max(reps)
            and not tm["repetitions_capped"], f"primeira repetição, mediana, mínimo e máximo ({label})")
    t.check(tm["time_total_s"] < tm["region_wall_s"] and tm["time_total_excluded_s"] > 0,
            f"time_total_s exclui as repetições extras ({label})")


# ---------------- HotSpot3D ----------------
for precision in ("fp32", "fp64", "fp16dsr", "fp32t4", "tc16"):
    base = ["--precision", precision, "--nx", 130, "--ny", 66, "--nz", 6, "--steps", 25, "--seed", 11, "--rounding-seed", 5]
    a = t.hotspot(f"hs-bench-{precision}", *base, expect=None)
    if a.get("status") == "resource_unavailable":
        print(f"skip {precision}: {a.get('message')}")
        continue
    fa = os.path.join(a["_dir"], "final_state.bin")
    # Região mínima de pelo menos três simulações: com uma simulação já acima dela, uma repetição bastaria.
    region = max(0.05, 3 * a["timing"]["kernel_region_s"])
    r = t.hotspot(f"hs-reps-{precision}", *base, "--min-region-s", region)
    t.check(same_bytes(fa, os.path.join(r["_dir"], "final_state.bin")), f"repetições não mudam o estado final ({precision})")
    t.check(a["output"]["final_checksum"] == r["output"]["final_checksum"] and len(a["output"]["final_checksum"]) == 16,
            f"checksum igual com e sem repetições ({precision})")
    repetitions_ok(r, f"hotspot3d {precision}")
    t.check(a["timing"]["repetitions"] == 1 and a["timing"]["kernel_time_per_sim_s"] == a["timing"]["kernel_region_s"],
            f"sem --min-region-s, uma repetição ({precision})")
    g = t.hotspot(f"hs-graph-{precision}", *base, "--cuda-graph", "--min-region-s", region)
    t.check(same_bytes(fa, os.path.join(g["_dir"], "final_state.bin")) and g["timing"]["repetitions"] > 1,
            f"repetições com grafo CUDA dão o mesmo estado ({precision})")
    v = t.hotspot(f"hs-validate-{precision}", *base, "--mode", "validate", "--state-every", 5, "--state-stride", 2)
    s = t.hotspot(f"hs-post-{precision}", *base, "--post-sample-every", 5, "--state-stride", 2, "--min-region-s", 0.02)
    t.check(v["output"]["final_checksum"] == a["output"]["final_checksum"], f"checksum igual no modo validate ({precision})")
    t.check(same_samples(v["_dir"], s["_dir"]), f"amostras depois da região == amostras do validate, bit a bit ({precision})")
    t.check(s["output"]["post_checksum_equal"] is True and same_bytes(fa, os.path.join(s["_dir"], "final_state.bin")),
            f"simulação das amostras termina no estado da medição ({precision})")

base = ["--precision", "fp32", "--nx", 130, "--ny", 66, "--nz", 6, "--steps", 25, "--seed", 11]
c = t.hotspot("hs-cap", *base, "--min-region-s", 100, "--max-repetitions", 3)
t.check(c["timing"]["repetitions"] == 3 and c["timing"]["repetitions_capped"] is True, "teto de repetições respeitado e marcado")
for bad in (["--mode", "validate", "--min-region-s", 1], ["--mode", "validate", "--post-sample-every", 5],
            ["--per-step-events", "--min-region-s", 1]):
    p = t.run([t.exe("hotspot3d"), "--output-dir", os.path.join(t.out, "hs-usage"), *base, *bad], expect=None)
    t.check(p.returncode == 2, f"uso inválido: {' '.join(map(str, bad))}")
t.check(not glob.glob(os.path.join(t.out, "*", "*.tmp-*")), "nenhum JSON temporário sobrando")


# ---------------- Fletcher ----------------
def fletcher(build, tag, *extra, expect=0):
    out = os.path.join(t.out, tag)
    p = t.run([os.path.join(t.build, build, "fletcher_CUDA"), "TTI", 32, 32, 32, 4, 12.5, 12.5, 12.5, 0.001, 0.05, 32, 8,
               "--output-dir", out, "--nvml-interval-ms", 0, *extra], expect=None)
    if p.returncode == 5:
        return None
    if p.returncode != expect:
        raise AssertionError(f"{build} {tag}: código {p.returncode}\n{p.stderr[-2000:]}")
    with open(os.path.join(out, "result.json")) as f:
        r = json.load(f)
    r["_dir"] = out
    return r


for build in ("fletcher", "fletcher_fp64", "fletcher_fp16ssr", "fletcher_q16sr", "fletcher_bfp8tc16"):
    if not os.path.exists(os.path.join(t.build, build, "fletcher_CUDA")):
        print(f"skip {build}: não compilado")
        continue
    seed = ["--rounding-seed", 9]
    a = fletcher(build, f"fl-bench-{build}", "--save-q", *seed)
    if a is None:
        print(f"skip {build}: recurso indisponível nesta GPU")
        continue
    fa, qa = (os.path.join(a["_dir"], n) for n in ("final_state.bin", "final_state_q.bin"))
    # Pelo menos três simulações (o FP64 leva 0,06 s por simulação nesta malha, na RTX 4090).
    region = max(0.05, 3 * a["timing"]["kernel_region_s"])
    r = fletcher(build, f"fl-reps-{build}", "--save-q", "--min-region-s", region, *seed)
    t.check(same_bytes(fa, os.path.join(r["_dir"], "final_state.bin")) and same_bytes(qa, os.path.join(r["_dir"], "final_state_q.bin")),
            f"repetições não mudam p nem q ({build})")
    t.check(a["output"]["final_checksum"] == r["output"]["final_checksum"] != "", f"checksum igual com e sem repetições ({build})")
    tm = r["timing"]
    reps = tm["kernel_region_repetitions_s"]
    t.check(tm["repetitions"] == len(reps) > 1 and tm["kernel_region_s"] == reps[0]
            and tm["kernel_time_per_sim_s"] == statistics.median(reps) and tm["kernel_region_total_s"] >= region
            and tm["region_wall_s"] >= tm["kernel_region_total_s"], f"repetições até a região mínima ({tm['repetitions']}; {build})")
    parts = sum(r["timing"][k] for k in ("alloc_s", "h2d_s", "graph_setup_s", "kernel_region_host_s", "d2h_s", "free_s"))
    t.check(abs(r["timing"]["time_total_s"] - parts) <= 1e-9 * max(1.0, parts),
            f"time_total_s de uma simulação: soma das janelas da primeira repetição ({build})")
    g = fletcher(build, f"fl-graph-{build}", "--cuda-graph", "--min-region-s", region, *seed)
    t.check(same_bytes(fa, os.path.join(g["_dir"], "final_state.bin")) and g["timing"]["repetitions"] > 1,
            f"repetições com grafo CUDA dão o mesmo estado ({build})")
    v = fletcher(build, f"fl-validate-{build}", "--mode", "validate", "--state-every", 10, "--state-stride", 2, "--save-q", *seed)
    s = fletcher(build, f"fl-post-{build}", "--post-sample-every", 10, "--state-stride", 2, "--save-q", "--min-region-s", 0.02, *seed)
    t.check(v["output"]["final_checksum"] == a["output"]["final_checksum"], f"checksum igual no modo validate ({build})")
    t.check(same_samples(v["_dir"], s["_dir"]) and same_samples(v["_dir"], s["_dir"], "states_q"),
            f"amostras de p e q depois da região == validate, bit a bit ({build})")
    t.check(s["output"]["post_checksum_equal"] is True, f"simulação das amostras termina no estado da medição ({build})")

for bad in (["--mode", "validate", "--min-region-s", 1], ["--mode", "validate", "--post-sample-every", 5]):
    p = t.run([os.path.join(t.build, "fletcher", "fletcher_CUDA"), "TTI", 32, 32, 32, 4, 12.5, 12.5, 12.5, 0.001, 0.05, 32, 8,
               "--output-dir", os.path.join(t.out, "fl-usage"), "--nvml-interval-ms", 0, *bad], expect=None)
    t.check(p.returncode == 2, f"uso inválido no Fletcher: {' '.join(map(str, bad))}")
t.finish()
