"""Nsight Compute counters from a separate, untimed workload row (DEC-027)."""
import csv
import io
import os
import shutil
import subprocess


KERNEL = {"hotspot3d": "hotspot_[a-z0-9_]+_kernel", "fletcher": "kernel_propagate"}
METRICS = [
    "gpu__time_duration.sum",
    "dram__bytes_read.sum",
    "dram__bytes_write.sum",
    "dram__throughput.avg.pct_of_peak_sustained_elapsed",
    "lts__t_bytes.sum",
    "lts__t_sector_hit_rate.pct",
    "sm__throughput.avg.pct_of_peak_sustained_elapsed",
    "sm__warps_active.avg.pct_of_peak_sustained_active",
    "launch__registers_per_thread",
    "launch__grid_size",
    "launch__block_size",
]

# Application replay with no cache flush lets the preceding stencil launches prime L2.
CACHE_REPLAY = {"cold": ("all", "kernel"), "warm": ("none", "application")}


def find_ncu(build):
    if ncu := shutil.which("ncu"):
        return ncu
    candidates = [shutil.which("nvcc")]
    cache = build / "CMakeCache.txt"
    if cache.is_file():
        candidates.extend(line.split("=", 1)[1] for line in cache.read_text().splitlines()
                          if line.startswith("CMAKE_CUDA_COMPILER:"))
    for compiler in filter(None, candidates):
        path = os.path.join(os.path.dirname(os.path.realpath(compiler.strip())), "ncu")
        if os.access(path, os.X_OK):
            return path
    return None


def number(text):
    t = (text or "").replace(",", "").strip()
    try:
        return float(t)
    except ValueError:
        return t


def parse_raw_csv(text):
    """Página raw do ncu em CSV: cabeçalho, linha de unidades (coluna ID vazia) e uma linha por lançamento."""
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if not rows or "ID" not in rows[0]:
        return [], {}
    header, body = rows[0], rows[1:]
    units = {}
    if body and body[0][header.index("ID")] == "":
        units = {h: u for h, u in zip(header, body[0]) if u}
        body = body[1:]
    return [dict(zip(header, r)) for r in body], units


def collect(build, workload, row, directory, *, count, cache, host_memory, cpus):
    import common as C

    cache_control, replay_mode = CACHE_REPLAY[cache]
    settings = {"cache": cache, "cache_control": cache_control, "replay_mode": replay_mode, "clock_control": "none"}
    if not (ncu := find_ncu(build)):
        return {**settings, "status": "ncu_unavailable", "reason": "Nsight Compute not available in the staged environment"}
    version = subprocess.run([ncu, "--version"], capture_output=True, text=True, env=C.run_env(), timeout=10)
    settings["profiler_version"] = version.stdout.strip()
    if version.returncode or not settings["profiler_version"]:
        return {**settings, "status": "profile_failed", "reason": "Could not identify the Nsight Compute version"}
    app, binary = row["application"], row["precision"]
    fused = {"fp32t4": 4, "fp32dt4": 4, "fp32t2": 2, "fp32dt2": 2}.get(binary, 1)
    skip = max(0, C.workload_steps(workload) // fused // 2 - 1)
    settings.update(launch_skip=skip, requested_launches=count, fused_steps=fused)
    options = ["--no-save-final", "--rounding-seed", row["rounding_seed"]]
    if app == "hotspot3d":
        options += ["--warmup-launches", "0"]
    command = C.command(build, workload, binary, str(directory / "app"), "stencil-profile", 0,
                        "benchmark", 0, 0, host_memory, options)
    record = C.run_process([ncu, "--target-processes", "all", "--kernel-name", "regex:" + KERNEL[app],
                            "--cache-control", cache_control, "--replay-mode", replay_mode, "--clock-control", "none",
                            "--launch-skip", str(skip), "--launch-count", str(count), "--metrics", ",".join(METRICS),
                            "--export", str(directory / "profile"), *command], directory, 1800, C.run_env(), cpus)
    C.write_json(directory / "execution.json", record)
    log = (directory / "stdout.txt").read_text() + (directory / "stderr.txt").read_text()
    report = directory / "profile.ncu-rep"
    if "ERR_NVGPUCTRPERM" in log:
        return {**settings, "status": "counter_permission_denied", "reason": "Driver restricts GPU performance counters"}
    if record["timed_out"]:
        return {**settings, "status": "timeout", "reason": "Profiler time limit exceeded"}
    if record["exit_code"] or not report.is_file():
        return {**settings, "status": "profile_failed", "reason": f"Nsight Compute exit {record['exit_code']}"}
    parsed = subprocess.run([ncu, "--import", str(report), "--csv", "--page", "raw", "--print-units", "base"],
                            capture_output=True, text=True, env=C.run_env(), timeout=180)
    (directory / "ncu_raw.csv").write_text(parsed.stdout)
    (directory / "ncu_import.stderr").write_text(parsed.stderr)
    launches, units = parse_raw_csv(parsed.stdout)
    if parsed.returncode or not launches:
        return {**settings, "status": "no_launches_profiled", "reason": "No usable launches in Nsight Compute report"}
    if len(launches) != count:
        return {**settings, "status": "profile_failed", "reason": f"Expected {count} launches, found {len(launches)}"}
    native = C.load_json(directory / "app/result.json")
    config = native.get("config", {})
    memory = native.get("memory", {})
    cell_updates = config.get("cell_updates")
    steps = config.get("steps")
    points = cell_updates // steps if cell_updates and steps and cell_updates % steps == 0 else None
    return {**settings, "status": "ok", "launches": len(launches), "units": units, "report_sha256": C.sha256(report),
            "min_bytes_per_update": memory.get("min_bytes_per_update"),
            "app_device_bytes": memory.get("app_device_bytes"), "l2_cache_bytes": native.get("device", {}).get("l2_cache_bytes"),
            "cell_updates": cell_updates, "point_steps_per_launch": points * fused if points is not None else None}
