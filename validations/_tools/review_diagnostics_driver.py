#!/usr/bin/env python3
"""V23 · diagnósticos das revisões independentes, executados dentro da imagem do estudo.

Protocolo: validations/review-diagnostics/protocolo.md. O script do passo (review-diagnostics.sh) aplica os controles
de CPU e GPU no nó e chama este driver em cada fase:

  design       sorteia a ordem das 12 células em cada um dos 6 blocos (itens a e b)
  graph-check  estado final de 200 passos com e sem --cuda-graph, por implementação e malha (SHA-256 igual)
  timing       um bloco dos itens a e b, na ordem sorteada
  horizon      item c: execuções de 10.000 passos com estados em 0, 2.500, 5.000, 7.500 e 10.000, comparados com a
               referência FP64 pelo stencil_compare; os estados são apagados depois de comparados

Só usa a biblioteca padrão.
"""

import argparse
import csv
import hashlib
import itertools
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

IMPLEMENTATIONS = ("fp32", "fp32mixed", "bf16")
GRIDS = (512, 1024)
GRAPH = (0, 1)
CPUS = (12, 13, 14, 15)
DESIGN_SEED = 20261207
BLOCKS = 6
ARMS = {1: "base", 2: "low", 3: "base", 4: "low", 5: "base", 6: "low"}
X1_SEEDS = ("10152557716779185918", "2454401056476205176")
SERIES = ([("state-sr", m) for m in range(6, 11)] + [("increment-sr", m) for m in range(3, 9)]
          + [("increment-rn", m) for m in range(8, 11)])
HORIZON_STEPS = 10000
CHECKPOINT_EVERY = 2500
DESIGN_FIELDS = ("block", "arm", "order", "implementation", "grid", "graph")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cpu_freqs():
    freqs = {}
    for cpu in CPUS:
        try:
            freqs[cpu] = int(Path(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_cur_freq").read_text())
        except (OSError, ValueError):
            freqs[cpu] = None
    return freqs


def grid_args(grid):
    return ["--nx", str(grid), "--ny", str(grid), "--nz", "8", "--input", "synthetic", "--seed", "1",
            "--device", "0", "--host-memory", "pinned"]


def run(cmd, directory):
    directory.mkdir(parents=True)
    (directory / "command.json").write_text(json.dumps(cmd) + "\n")
    with open(directory / "stdout.txt", "w") as out, open(directory / "stderr.txt", "w") as err:
        return subprocess.run(cmd, stdout=out, stderr=err, check=False).returncode


def append_csv(path, fields, row):
    new = not path.exists()
    with open(path, "a", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow(row)


def design(args):
    rows = []
    for block in range(1, BLOCKS + 1):
        cells = list(itertools.product(IMPLEMENTATIONS, GRIDS, GRAPH))
        random.Random(DESIGN_SEED + block).shuffle(cells)
        rows += [dict(block=block, arm=ARMS[block], order=order, implementation=impl, grid=grid, graph=graph)
                 for order, (impl, grid, graph) in enumerate(cells, 1)]
    with open(args.out / "design.csv", "w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=DESIGN_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} ensaios em {BLOCKS} blocos")
    return 0


def graph_check(args):
    hotspot = Path(args.build) / "hotspot3d"
    root = args.out / "graph-check"
    fields = ("implementation", "grid", "graph", "exit_code", "final_state_sha256")
    ok = True
    for impl, grid in itertools.product(IMPLEMENTATIONS, GRIDS):
        hashes = set()
        for graph in GRAPH:
            directory = root / f"{impl}-{grid}-graph{graph}"
            cmd = [str(hotspot), "--precision", impl, *grid_args(grid), "--steps", "200", "--block-x", "64",
                   "--block-y", "4", "--output-dir", str(directory), "--run-id", directory.name, "--mode", "validate",
                   "--nvml-interval-ms", "0", "--rounding-seed", "1", *(["--cuda-graph"] if graph else [])]
            code = run(cmd, directory)
            state = directory / "final_state.bin"
            digest = sha256(state) if code == 0 and state.is_file() else ""
            hashes.add(digest)
            ok = ok and code == 0 and bool(digest)
            append_csv(args.out / "graph-check.csv", fields, dict(implementation=impl, grid=grid, graph=graph,
                                                                  exit_code=code, final_state_sha256=digest))
            if state.is_file():
                state.unlink()
        ok = ok and len(hashes) == 1
    print("graph-check", "ok" if ok else "FALHOU")
    return 0 if ok else 1


def timing(args):
    hotspot = Path(args.build) / "hotspot3d"
    with open(args.out / "design.csv", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if int(row["block"]) == args.block]
    if not rows or any(row["arm"] != args.arm for row in rows):
        print(f"Bloco {args.block} ausente ou com braço diferente de {args.arm}", file=sys.stderr)
        return 2
    fields = ("block", "arm", "order", "implementation", "grid", "graph", "run_dir", "exit_code",
              *(f"cpu{c}_khz_before" for c in CPUS), *(f"cpu{c}_khz_after" for c in CPUS))
    (args.out / f"affinity-block-{args.block}.txt").write_text(" ".join(map(str, sorted(os.sched_getaffinity(0)))) + "\n")
    failures = 0
    for row in rows:
        name = f"b{int(row['block']):02d}-o{int(row['order']):02d}-{row['implementation']}-{row['grid']}-g{row['graph']}"
        directory = args.out / "timing" / name
        grid = int(row["grid"])
        cmd = [str(hotspot), "--precision", row["implementation"], *grid_args(grid), "--steps", "5000",
               "--block-x", "64", "--block-y", "4", "--output-dir", str(directory), "--run-id", name,
               "--mode", "benchmark", "--nvml-interval-ms", "20", "--warmup-ms", "500", "--rounding-seed", "1",
               "--min-region-s", "10", "--no-save-final", *(["--cuda-graph"] if row["graph"] == "1" else [])]
        before = cpu_freqs()
        code = run(cmd, directory)
        after = cpu_freqs()
        failures += code != 0
        append_csv(args.out / "timing.csv", fields, {
            **{key: row[key] for key in DESIGN_FIELDS}, "run_dir": f"timing/{name}", "exit_code": code,
            **{f"cpu{c}_khz_before": before[c] for c in CPUS}, **{f"cpu{c}_khz_after": after[c] for c in CPUS}})
    print(f"bloco {args.block}: {len(rows)} ensaios, {failures} com erro")
    return 0 if failures == 0 else 1


def series_args(series, m):
    if series == "state-sr":
        return ["--precision", "exmyd", "--state-format", f"e5m{m}", "--state-rounding", "stochastic"]
    rounding = "stochastic" if series == "increment-sr" else "nearest"
    return ["--precision", "exmyd", "--state-format", "e8m23", "--state-rounding", "nearest",
            "--increment-format", f"e5m{m}", "--increment-rounding", rounding]


def horizon_run(hotspot, directory, grid, extra, seed):
    cmd = [str(hotspot), *extra, *grid_args(grid), "--steps", str(HORIZON_STEPS), "--output-dir", str(directory),
           "--run-id", directory.name, "--mode", "validate", "--nvml-interval-ms", "0", "--diagnostics",
           "--checkpoint-every", str(CHECKPOINT_EVERY), "--no-save-final", "--rounding-seed", seed]
    return run(cmd, directory)


def state_files(directory, step):
    base = directory / "checkpoints" / f"step_{step:08d}"
    return base.with_suffix(".bin"), base.with_suffix(".json")


def compare(compare_bin, reference, candidate, grid, output):
    rbin, rjson = reference
    cbin, cjson = candidate
    rd, cd = json.loads(rjson.read_text()), json.loads(cjson.read_text())
    cmd = [str(compare_bin), "--reference", str(rbin), "--reference-dtype", rd["dtype"], "--candidate", str(cbin),
           "--candidate-dtype", cd["dtype"], "--shape", f"{grid},{grid},8", "--output", str(output)]
    for side, descriptor in (("reference", rd), ("candidate", cd)):
        if "scale" in descriptor:
            cmd += [f"--{side}-scale", repr(float(descriptor["scale"])), f"--{side}-offset",
                    repr(float(descriptor["offset"]))]
    process = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if process.returncode != 0:
        return {"error": process.stderr.strip() or f"stencil_compare {process.returncode}"}
    return json.loads(output.read_text())


def drop_states(directory, keep_root, label):
    """Guarda os descritores, o resultado e os SHA-256 dos estados no diretório de evidência; apaga os estados."""
    target = keep_root / label
    target.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.suffix == ".bin":
            rows.append(f"{sha256(path)}  {path.relative_to(directory).as_posix()}")
            path.unlink()
        elif path.is_file():
            destination = target / path.relative_to(directory)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
    (target / "states.sha256").write_text("\n".join(rows) + "\n")


def horizon(args):
    hotspot, compare_bin = Path(args.build) / "hotspot3d", Path(args.build) / "stencil_compare"
    work, keep = args.work / "horizon", args.out / "horizon"
    steps = list(range(0, HORIZON_STEPS + 1, CHECKPOINT_EVERY))
    fields = ("series", "m", "grid", "seed", "step", "exit_code", "max_abs_error", "rmse", "mean_signed_error",
              "relative_l2_error", "n_compared", "nonfinite_candidate", "error")
    failures = 0
    references = {}
    for grid in GRIDS:
        directory = work / f"ref-fp64-{grid}"
        code = horizon_run(hotspot, directory, grid, ["--precision", "fp64"], X1_SEEDS[0])
        if code != 0:
            print(f"referência {grid} falhou ({code})", file=sys.stderr)
            return 1
        references[grid] = directory
    for (series, m), grid in itertools.product(SERIES, GRIDS):
        for seed in (X1_SEEDS if series.endswith("-sr") else X1_SEEDS[:1]):
            label = f"{series}-e5m{m}-{grid}-s{seed[:6]}"
            directory = work / label
            code = horizon_run(hotspot, directory, grid, series_args(series, m), seed)
            failures += code != 0
            kept = keep / label
            kept.mkdir(parents=True, exist_ok=True)
            for step in steps:
                metrics = {"error": f"execução com código {code}"}
                if code == 0:
                    metrics = compare(compare_bin, state_files(references[grid], step), state_files(directory, step),
                                      grid, kept / f"compare-step{step:05d}.json")
                failures += "error" in metrics
                append_csv(args.out / "horizon.csv", fields, {
                    "series": series, "m": m, "grid": grid, "seed": seed, "step": step, "exit_code": code,
                    **{key: metrics.get(key, "") for key in fields[6:]}})
            if directory.exists():
                drop_states(directory, keep, label)
    for grid, directory in references.items():
        drop_states(directory, keep, directory.name)
    print(f"horizonte: {failures} falhas")
    return 0 if failures == 0 else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=("design", "graph-check", "timing", "horizon"))
    parser.add_argument("--out", type=Path, required=True, help="Diretório de evidência do passo")
    parser.add_argument("--build", help="Diretório de build com hotspot3d e stencil_compare")
    parser.add_argument("--work", type=Path, help="Área temporária para os estados do item c")
    parser.add_argument("--block", type=int)
    parser.add_argument("--arm", choices=("base", "low"))
    args = parser.parse_args()
    handlers = {"design": design, "graph-check": graph_check, "timing": timing, "horizon": horizon}
    return handlers[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
