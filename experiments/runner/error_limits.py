#!/usr/bin/env python3
"""Limites de erro por workload (DEC-024) — Fase 1 (coleta).

Para cada workload, executa a referência FP64 com o passo de tempo do modelo e com dt/2 e dt/4 até o mesmo tempo
físico (2x e 4x os passos) e compara os pares consecutivos (dt com dt/2, dt/2 com dt/4) com stencil_compare. As
diferenças estimam o erro de truncamento temporal do esquema — um limite inferior do erro de discretização total,
que inclui o espacial —, com a ordem de convergência observada nos três níveis (calculada na Fase 2, como a
extrapolação de Richardson; analysis/). Junto com a tolerância declarada por cada aplicação, define os limites
com que os erros de precisão são julgados:

  HotSpot3D: tolerância do modelo, PRECISION = 0,001 K ("required precision in degrees", 3D.cu do Rodinia, que
             fixa dt para que a maior elevação de temperatura por passo seja 0,001 K); dt/2^k por --dt-scale
             (Euler explícito, ordem 1 no tempo).
  Fletcher:  tolerância do comparador do próprio projeto original, scripts/compare_fp.py (|a - b| <= 0,1 x o
             maior |referência| acumulado por plano z); dt/2^k pelo argumento DT (salto de rã, ordem 2, com a
             fonte amostrada um passo antes). A fonte é somada ao campo a cada passo sem o fator dt^2
             (kernel_insert_source), o que equivale a uma força s(t)/dt^2: a cada divisão de dt a amplitude da
             solução quadruplica (verificado: fator de ajuste ótimo 4,00). Por linearidade, o estado mais fino é
             comparado dividido por 4 (escala exata em binário).

Os resultados são determinísticos (estados idênticos bit a bit entre execuções): uma execução por nível basta.
Os estados são apagados após as comparações (hashes em states.sha256). Saída: error_limits.csv, uma linha por
par comparado.
"""
import argparse
import csv
import os
import shutil
import socket
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

LEVELS = 3  # dt, dt/2, dt/4
# Ordem temporal teórica do esquema e tolerância declarada pela aplicação, com a métrica de stencil_compare a que se aplica.
SCHEMES = {
    "hotspot3d": {"time_order_theory": 1, "amplitude_scale_per_halving": 1, "app_tolerance": 0.001,
                  "app_tolerance_metric": "max_abs_error",
                  "app_tolerance_source": "Rodinia 3.1 hotspot3D/3D.cu: #define PRECISION 0.001 (K)"},
    "fletcher": {"time_order_theory": 2, "amplitude_scale_per_halving": 4, "app_tolerance": 0.1,
                 "app_tolerance_metric": "max_abs_error_rel_reference_max",
                 "app_tolerance_source": "fletcher-default scripts/compare_fp.py: DEFAULT_MAX_ERROR = 1.0e-1, "
                                         "relativo ao maior |referência| global (DEC-024)"},
}
METRICS = ["relative_l2_error", "diff_l2_norm", "reference_l2_norm", "max_abs_error", "rmse", "reference_max_abs",
           "max_abs_error_rel_reference_max", "max_abs_error_rel_running_plane_max", "nonfinite_candidate",
           "nonfinite_reference"]


def f32(x):
    """Valor float32 (o Fletcher lê seus argumentos com atof e os guarda em float)."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


def refined(w, k):
    """Workload com dt/2^k até o mesmo tempo físico e opções extras da linha de comando."""
    if w["application"] == "hotspot3d":
        base = float(w.get("dt_scale") or 1.0)  # malhas cúbicas com passo reduzido (DEC-028)
        return dict(w, steps=str(int(w["steps"]) << k)), (["--dt-scale", repr(base * 0.5 ** k)] if k else [])
    return dict(w, dt=repr(f32(float(w["dt"])) * 0.5 ** k)), []  # divisão exata do float de dt


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--workload-id", action="append", required=True, help="repetível")
    ap.add_argument("--workloads", action="append", help="catálogo (repetível); padrão: todos os de experiments/workloads/")
    ap.add_argument("--device", default="0")
    ap.add_argument("--output-root", default=os.path.join(C.ROOT, "data", "raw"))
    ap.add_argument("--campaign-id")
    args = ap.parse_args()

    catalogs = args.workloads or C.workload_catalogs()
    catalog = C.load_workloads(catalogs)
    missing = [w for w in args.workload_id if w not in catalog]
    if missing:
        raise SystemExit(f"workloads desconhecidos: {missing}")
    build = os.path.abspath(args.build_dir)
    exes = {app: C.executable(build, app, C.REFERENCE) for app in sorted({catalog[w]["application"] for w in args.workload_id})}
    host = socket.gethostname()
    camp_id = args.campaign_id or f"error_limits_{host}_{C.utcnow().replace(':', '').replace('-', '')[:15]}Z"
    camp = os.path.join(os.path.abspath(args.output_root), camp_id)
    if os.path.exists(camp):
        raise SystemExit(f"campanha já existe: {camp}")
    os.makedirs(os.path.join(camp, "inputs"))
    for path in catalogs:
        app = os.path.basename(os.path.dirname(os.path.abspath(path)))
        stem = os.path.splitext(os.path.basename(path))[0]
        shutil.copy2(path, os.path.join(camp, "inputs", f"{stem}_{app}.csv"))
    C.write_json(os.path.join(camp, "campaign.json"), {
        "campaign_id": camp_id, "kind": "error_limits", "hostname": host, "created_utc": C.utcnow(),
        "workloads": [catalog[w] for w in args.workload_id], "levels": LEVELS, "schemes": SCHEMES,
        "reference": C.REFERENCE, "binary_sha256": {app: C.sha256(e) for app, e in exes.items()},
        "git": C.git_state(), "build_git": C.build_git_info(build), "environment": C.environment_identity(),
        "device_index": args.device, "device_uuid": C.device_uuid(args.device), "fixed_env": C.BASE_ENV,
        "argv": sys.argv})
    C.collect_environment(os.path.join(camp, "environment"), build)
    env = C.run_env()

    def run(w, k):
        wk, extra = refined(w, k)
        d = os.path.join(camp, w["workload_id"], f"dt_div{1 << k}")
        cmd = C.command(build, wk, C.REFERENCE, d, f"{camp_id}-{w['workload_id']}-dt_div{1 << k}", args.device,
                        "validate", 0, 0, extra=extra)
        rec = C.run_process(cmd, d, None, env)
        if rec["exit_code"] != 0:
            raise SystemExit(f"falha em {w['workload_id']} dt/{1 << k} (código {rec['exit_code']}); ver {d}/stderr.txt")
        res = C.load_json(os.path.join(d, "result.json"))
        # dt efetivo: params.dt no HotSpot3D (já com --dt-scale), config.dt no Fletcher
        return os.path.join(d, "final_state.bin"), res["config"]["steps"], (res.get("params") or res["config"])["dt"]

    out_csv = os.path.join(camp, "error_limits.csv")
    with open(out_csv, "w", newline="") as f, open(os.path.join(camp, "states.sha256"), "w") as hashes:
        wr = csv.writer(f)
        wr.writerow(["workload_id", "application", "level_coarse", "dt_coarse", "steps_coarse", "dt_fine", "steps_fine",
                     "reference_scale", *METRICS])
        for wid in args.workload_id:
            w = catalog[wid]
            scale = SCHEMES[w["application"]]["amplitude_scale_per_halving"]
            states = [run(w, k) for k in range(LEVELS)]
            for k in range(LEVELS - 1):
                (coarse, sc, dc), (fine, sf, df) = states[k], states[k + 1]
                if sf != 2 * sc or df * 2 != dc:
                    raise SystemExit(f"{wid}: nível {k + 1} com {sf} passos de {df}, esperado {2 * sc} de {dc / 2}")
                # Candidato: o nível mais grosso; referência: o mais fino (mais exato), na escala de amplitude do grosso.
                m = C.compare_states(build, fine, coarse, os.path.join(camp, wid, f"comparison_{k}_{k + 1}.json"),
                                     scale if scale != 1 else None)
                if m.get("error"):
                    raise SystemExit(f"{wid}: {m['error']}")
                wr.writerow([wid, w["application"], k, dc, sc, df, sf, scale, *[m.get(key, "") for key in METRICS]])
                f.flush()
                print(f"{wid}: dt/{1 << k} vs dt/{2 << k}: L2 relativo {m.get('relative_l2_error')}, "
                      f"erro máximo {m['max_abs_error']:.3e}", flush=True)
            for k, (state, _, _) in enumerate(states):
                hashes.write(f"{C.sha256(state)}  {wid}/dt_div{1 << k}/final_state.bin\n")
                os.remove(state)
    print(f"-> {out_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
