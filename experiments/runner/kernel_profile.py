#!/usr/bin/env python3
"""Tráfego de memória dos kernels (DEC-027) — Fase 1 (coleta), numa passada separada das medições de tempo.

Para cada workload × estratégia, executa a aplicação sob o Nsight Compute (ncu), que mede alguns lançamentos do
kernel de passo de tempo, repetindo cada um para ler os contadores: as durações daqui não substituem as das
campanhas. Métricas: bytes lidos e escritos na DRAM, tráfego e taxa de acerto do L2, percentuais do pico de DRAM e
de SM, ocupação atingida, duração sob perfil e configuração do lançamento. Junto, os pontos atualizados por
lançamento e o tráfego mínimo declarado por cada programa (result.json: min_bytes_per_update); a razão entre os
bytes medidos e o mínimo é calculada na Fase 2 (analysis/precision_tradeoff.Rmd, parâmetro profile).

Exige acesso aos contadores de desempenho da GPU. Por padrão o driver os restringe a administradores
(parâmetro RmProfilingAdminOnly = 1 em /proc/driver/nvidia/params; erro ERR_NVGPUCTRPERM): numa máquina própria,
o administrador habilita o acesso (opção NVreg_RestrictProfilingToAdminUsers=0 do módulo nvidia) ou executa como
root; no PCAD, depende da administração. Sem acesso, cada tentativa é registrada com o erro; nada é estimado.
"""
import argparse
import csv
import io
import os
import shutil
import socket
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

# O kernel de passo de tempo de cada aplicação, de todas as estratégias (tests/runner/test_unified_runner.py confere com
# os __global__ das fontes): no HotSpot3D, hotspot_<forma>_kernel (opt1, mixed, delta, temporal, ozaki, tensor e
# integer_tensor); no Fletcher, kernel_propagate e suas variantes de Tensor Cores.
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
FIELDS = ["workload_id", "application", "precision", "status", "launch_id", "kernel_name",
          "updated_points_per_launch", "min_bytes_per_update", *METRICS]


def find_ncu(given, build_dir):
    """ncu dado, no PATH, ao lado do nvcc do PATH ou ao lado do compilador CUDA do build (CMakeCache.txt)."""
    if given:
        candidates = [given]
    else:
        candidates = [shutil.which("ncu")]
        nvccs = [shutil.which("nvcc")]
        try:
            with open(os.path.join(build_dir, "CMakeCache.txt")) as f:
                nvccs += [line.split("=", 1)[1].strip() for line in f if line.startswith("CMAKE_CUDA_COMPILER:")]
        except OSError:
            pass
        candidates += [os.path.join(os.path.dirname(os.path.realpath(n)), "ncu") for n in nvccs if n]
    for c in candidates:
        if c and os.access(c, os.X_OK):
            return c
    raise SystemExit("ncu (Nsight Compute) não encontrado: use --ncu CAMINHO")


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--workload-id", action="append", required=True, help="repetível")
    ap.add_argument("--workloads", action="append", help="catálogo (repetível); padrão: todos os de experiments/workloads/")
    ap.add_argument("--precisions", help="lista separada por vírgula; padrão: todas as estratégias da aplicação")
    ap.add_argument("--launch-skip", type=int, default=3, help="lançamentos do kernel ignorados no início")
    ap.add_argument("--launch-count", type=int, default=3, help="lançamentos medidos")
    ap.add_argument("--ncu", help="caminho do ncu (padrão: PATH ou ao lado do nvcc)")
    ap.add_argument("--device", default="0")
    ap.add_argument("--timeout-s", type=float, default=1800)
    ap.add_argument("--output-root", default=os.path.join(C.ROOT, "data", "raw"))
    ap.add_argument("--campaign-id")
    args = ap.parse_args()

    catalogs = args.workloads or C.workload_catalogs()
    catalog = C.load_workloads(catalogs)
    missing = [w for w in args.workload_id if w not in catalog]
    if missing:
        raise SystemExit(f"workloads desconhecidos: {missing}")
    build = os.path.abspath(args.build_dir)
    ncu = find_ncu(args.ncu, build)
    ncu_version = subprocess.run([ncu, "--version"], capture_output=True, text=True).stdout.strip().splitlines()[-1:]
    runs = []
    for wid in args.workload_id:
        app = catalog[wid]["application"]
        precs = [p for p in args.precisions.split(",") if p] if args.precisions else list(C.PRECISIONS[app])
        bad = [p for p in precs if p not in C.PRECISIONS[app]]
        if bad:
            raise SystemExit(f"estratégias inexistentes em {app}: {bad}")
        runs += [(wid, p) for p in precs]
    host = socket.gethostname()
    camp_id = args.campaign_id or f"kernel_profile_{host}_{C.utcnow().replace(':', '').replace('-', '')[:15]}Z"
    camp = os.path.join(os.path.abspath(args.output_root), camp_id)
    if os.path.exists(camp):
        raise SystemExit(f"campanha já existe: {camp}")
    os.makedirs(os.path.join(camp, "inputs"))
    for path in catalogs:
        app = os.path.basename(os.path.dirname(os.path.abspath(path)))
        shutil.copy2(path, os.path.join(camp, "inputs", f"workloads_{app}.csv"))
    exes = sorted({C.executable(build, catalog[w]["application"], p) for w, p in runs})
    C.write_json(os.path.join(camp, "campaign.json"), {
        "campaign_id": camp_id, "kind": "kernel_profile", "hostname": host, "created_utc": C.utcnow(),
        "runs": [{"workload_id": w, "precision": p} for w, p in runs], "metrics": METRICS, "kernels": KERNEL,
        "launch_skip": args.launch_skip, "launch_count": args.launch_count, "ncu": ncu_version,
        "binary_sha256": {os.path.relpath(e, build): C.sha256(e) for e in exes}, "git": C.git_state(),
        "build_git": C.build_git_info(build), "environment": C.environment_identity(), "device_index": args.device,
        "device_uuid": C.device_uuid(args.device), "fixed_env": C.BASE_ENV, "argv": sys.argv})
    C.collect_environment(os.path.join(camp, "environment"), build)
    env = C.run_env()

    out_csv = os.path.join(camp, "kernel_profile.csv")
    units_all = {}
    with open(out_csv, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        wr.writeheader()
        for wid, prec in runs:
            w = catalog[wid]
            d = os.path.join(camp, wid, prec)
            # Sem aquecimento (o HotSpot3D também lança o kernel numa malha mínima antes, desligado aqui) e sem NVML:
            # todos os lançamentos do kernel são do laço de passos na malha real; estado final não gravado.
            extra = ["--no-save-final"] + (["--warmup-launches", "0"] if w["application"] == "hotspot3d" else [])
            app_cmd = C.command(build, w, prec, os.path.join(d, "app"), f"{camp_id}-{wid}-{prec}", args.device,
                                "benchmark", 0, 0, extra=extra)
            cmd = [ncu, "--target-processes", "all", "--kernel-name", f"regex:{KERNEL[w['application']]}",
                   "--launch-skip", str(args.launch_skip), "--launch-count", str(args.launch_count),
                   "--metrics", ",".join(METRICS), "--export", os.path.join(d, "profile"), "--force-overwrite",
                   *app_cmd]
            rec = C.run_process(cmd, d, args.timeout_s, env)
            with open(os.path.join(d, "stdout.txt")) as so, open(os.path.join(d, "stderr.txt")) as se:
                log = so.read() + se.read()
            base = {"workload_id": wid, "application": w["application"], "precision": prec}
            rep = os.path.join(d, "profile.ncu-rep")
            if "ERR_NVGPUCTRPERM" in log:
                status = "counter_permission_denied"
            elif rec["timed_out"]:
                status = "timeout"
            elif rec["exit_code"] != 0 or not os.path.exists(rep):
                status = f"ncu_error_{rec['exit_code']}"
            else:
                status = "ok"
            if status != "ok":
                wr.writerow({**base, "status": status})
                print(f"{wid} {prec}: {status} (ver {os.path.relpath(d, camp)}/stdout.txt)", flush=True)
                continue
            res_path = os.path.join(d, "app", "result.json")
            res = C.load_json(res_path) if os.path.exists(res_path) else {}
            cfg = res.get("config") or {}
            per_launch = cfg.get("updated_points_per_step", cfg.get("cells", ""))
            min_bytes = (res.get("memory") or {}).get("min_bytes_per_update", "")
            raw = subprocess.run([ncu, "--import", rep, "--csv", "--page", "raw", "--print-units", "base"],
                                 capture_output=True, text=True, env=env)  # LC_ALL=C: ponto decimal
            with open(os.path.join(d, "ncu_raw.csv"), "w") as g:
                g.write(raw.stdout)
            with open(rep + ".sha256", "w") as g:
                g.write(f"{C.sha256(rep)}  profile.ncu-rep\n")
            launches, units = parse_raw_csv(raw.stdout)
            units_all.update(units)
            if not launches:
                wr.writerow({**base, "status": "no_launches_profiled"})
                continue
            for row in launches:
                wr.writerow({**base, "status": status, "launch_id": row.get("ID", ""),
                             "kernel_name": row.get("Kernel Name", ""), "updated_points_per_launch": per_launch,
                             "min_bytes_per_update": min_bytes, **{m: number(row.get(m, "")) for m in METRICS}})
            f.flush()
            print(f"{wid} {prec}: {len(launches)} lançamentos medidos", flush=True)
    C.write_json(os.path.join(camp, "kernel_profile_units.json"), {m: units_all.get(m, "") for m in METRICS})
    print(f"-> {out_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
