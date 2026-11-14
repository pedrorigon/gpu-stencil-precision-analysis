#!/usr/bin/env python3
"""Validação das estratégias (DEC-045), Fase 2: funcionamento, erro, tempo e vídeos de cada estratégia, sem GPU.

Lê uma ou mais consolidações das cadeias (shards.py consolidate ... --into DIR: runs_all.csv, evolution_all.csv e as
campanhas de cada nó) e grava em SAÍDA:
  execucoes.csv    a tentativa que vale de cada linha do desenho: a primeira válida ou, sem nenhuma válida, a última;
  repeticoes.csv   o tempo de kernel de cada repetição interna dessas execuções (result.json);
  evolucao.csv     o erro de cada amostra do campo contra a do FP64 no mesmo passo, nas execuções válidas com acurácia;
  estrategias.csv  uma linha por nó, aplicação e estratégia: funcionamento, erro, tempo e indicadores de bimodalidade;
  achados.csv      o que pede correção, inspeção ou só registro, com a evidência;
  videos/<nó>/<aplicação>/<estratégia>-<campo>.gif  FP64, estratégia e |diferença| ao longo do tempo (réplica 1), no
                   formato dos GIFs de 09/11: plano xz pela fonte no Fletcher, plano xy da camada do meio no HotSpot3D;
  figuras/         os gráficos de analysis/strategy_validation_figures.R (tempo, histogramas e evolução do erro);
  index.html       tudo junto, com caminhos relativos.
Nada é excluído: tentativas inválidas e falhas entram nas contagens e nos achados. Com 10 execuções, a bimodalidade é um
sinal para inspeção, não um teste: o maior salto entre tempos vizinhos com pelo menos max(2, n/10) tempos de cada lado
separa dois grupos; a suspeita vem quando o salto vale pelo menos 4 desvios-padrão de dentro dos grupos e pelo menos 0,5%
da mediana (limites fixados antes dos dados). O coeficiente de Sarle sai junto, como informação: com 10 pontos, dois
grupos perfeitamente separados de 5 dão 0,566, quase no limite usual de 5/9.

Uso: analysis/strategy_validation.py CONSOLIDAÇÃO [...] --output SAÍDA [--no-videos] [--video-nodes N1,N2]
                                     [--workers N] [--no-figures]
"""
import argparse
import collections
import concurrent.futures
import csv
import html
import json
import math
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LogNorm, Normalize, SymLogNorm  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from render_propagation import read_values  # noqa: E402

SEPARATION_LIMIT = 4.0    # maior salto interior contra o desvio-padrão de dentro dos dois grupos que ele separa
GAP_REL_LIMIT = 0.005     # salto mínimo, relativo à mediana do tempo: abaixo disso, a diferença não importa
CV_LIMIT = 0.01           # coeficiente de variação do tempo acima do qual a estratégia é inspecionada
DECLARED_OUTCOMES = ("resource_unavailable", "domain_unsupported")  # resultados da combinação, não falhas (docs/09 §4)
FRAME_MS = 120
PLANES = {"fletcher": "xz", "hotspot3d": "xy"}
SAMPLE_FIELDS = {"fletcher": (("p", "states"), ("q", "states_q")), "hotspot3d": (("temperature", "states"),)}
SYMBOL = {"p": "p", "q": "q", "temperature": "T"}
RUN_COLUMNS = ["node", "campaign", "run_dir", "run_order", "replicate", "application", "precision", "workload_id",
               "rounding_seed", "stochastic", "accuracy", "status", "valid", "invalid_reasons", "attempt", "start_utc",
               "session", "slurm_job_id", "contaminated", "sm_clock_as_expected", "kernel_time_per_sim_s",
               "kernel_time_per_sim_min_s", "kernel_time_per_sim_max_s", "time_total_s", "runner_wall_s", "final_checksum",
               "acc_checksum_match", "evolution_status", "acc_criterion_metric", "acc_criterion_pass", "acc_relative_l2_error",
               "acc_q_relative_l2_error", "acc_max_abs_error", "acc_max_abs_error_rel_reference_max",
               "acc_q_max_abs_error_rel_reference_max", "acc_max_abs_error_rel_running_plane_max",
               "acc_q_max_abs_error_rel_running_plane_max", "acc_max_abs_error_rel_running_plane_max_interior",
               "acc_q_max_abs_error_rel_running_plane_max_interior", "acc_nonfinite_candidate", "acc_q_nonfinite_candidate",
               "output_nonfinite_count", "attempts"]
EVOLUTION_COLUMNS = ["node", "application", "precision", "workload_id", "replicate", "rounding_seed", "field", "step",
                     "time_s", "relative_l2_error", "max_abs_error", "max_abs_error_rel_reference_max",
                     "nonfinite_candidate", "bitwise_equal"]
REPETITION_COLUMNS = ["node", "application", "precision", "workload_id", "replicate", "run_order", "repetition", "kernel_s"]
FINDING_COLUMNS = ["node", "application", "precision", "tipo", "acao", "evidencia"]


# ---------------------------------------------------------------- arquivos
def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, columns):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def number(value):
    """Valor numérico de uma célula do CSV; None se vazia ou não numérica."""
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def truth(value):
    return str(value).strip().lower() in ("1", "true", "yes")


def registry():
    """(aplicação, estratégia) -> família e se é estocástica, do catálogo do repositório."""
    with open(ROOT / "experiments" / "strategies.json", encoding="utf-8") as f:
        apps = json.load(f)["applications"]
    return {(app, s["id"]): {"family": s["family"], "stochastic": s["stochastic"]} for app, items in apps.items() for s in items}


# ---------------------------------------------------------------- entrada
def load_runs(consolidations):
    """Todas as tentativas de todas as consolidações, cada uma com a pasta da sua campanha (_campaign)."""
    rows = []
    for base in map(Path, consolidations):
        for r in read_csv(base / "runs_all.csv"):
            r["_campaign"] = str(base / r["node"] / r["campaign"])
            rows.append(r)
    if not rows:
        raise SystemExit("nenhuma tentativa nas consolidações dadas")
    return rows


def select_attempts(rows):
    """A tentativa que vale de cada linha do desenho, por nó e campanha: a primeira válida (pela hora de início), ou a
    última, se nenhuma for válida; com o número de tentativas da linha."""
    groups = collections.defaultdict(list)
    for r in rows:
        groups[(r["node"], r["campaign"], r["run_order"])].append(r)
    chosen = []
    for attempts in groups.values():
        attempts.sort(key=lambda r: (r.get("start_utc", ""), number(r.get("attempt")) or 0))
        valid = [r for r in attempts if truth(r.get("valid"))]
        chosen.append(dict(valid[0] if valid else attempts[-1], attempts=len(attempts)))
    chosen.sort(key=lambda r: (r["node"], r["application"], r["precision"], number(r["replicate"]) or 0))
    return chosen


def repetition_times(chosen):
    """Tempo de kernel de cada repetição interna das execuções válidas (kernel_region_repetitions_s do result.json)."""
    out = []
    for r in chosen:
        result = Path(r["_campaign"]) / r["run_dir"] / "result.json"
        if not truth(r.get("valid")) or not result.exists():
            continue
        with result.open(encoding="utf-8") as f:
            times = (json.load(f).get("timing") or {}).get("kernel_region_repetitions_s") or []
        out += [{"node": r["node"], "application": r["application"], "precision": r["precision"],
                 "workload_id": r["workload_id"], "replicate": r["replicate"], "run_order": r["run_order"],
                 "repetition": i, "kernel_s": t} for i, t in enumerate(times, 1)]
    return out


def evolution_rows(consolidations, chosen):
    """O erro por passo das execuções escolhidas, válidas e com acurácia (evolution_all.csv de cada consolidação)."""
    keep = {(r["node"], r["campaign"], r["run_dir"]) for r in chosen if truth(r.get("valid"))}
    out = []
    for base in map(Path, consolidations):
        path = base / "evolution_all.csv"
        if path.exists():
            out += [e for e in read_csv(path) if (e["node"], e["campaign"], e["run_dir"]) in keep]
    return out


# ---------------------------------------------------------------- estatística
def describe(values):
    values = [v for v in values if v is not None]
    if not values:
        return {}
    median = statistics.median(values)
    mean = statistics.fmean(values)
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return {"n": len(values), "median": median, "mean": mean, "sd": sd, "cv": sd / mean if mean else None,
            "min": min(values), "max": max(values)}


def bimodality_coefficient(values):
    """Coeficiente de Sarle, (G1² + 1) / (G2 + 3(n−1)²/((n−2)(n−3))), com assimetria e curtose amostrais corrigidas; acima
    de 5/9, a forma sugere dois grupos. None com menos de 4 valores ou sem variação."""
    n = len(values)
    if n < 4:
        return None
    mean = sum(values) / n
    m2 = sum((x - mean) ** 2 for x in values) / n
    if m2 <= 0:
        return None
    g1 = sum((x - mean) ** 3 for x in values) / n / m2 ** 1.5
    g2 = sum((x - mean) ** 4 for x in values) / n / m2 ** 2 - 3
    big_g1 = g1 * math.sqrt(n * (n - 1)) / (n - 2)
    big_g2 = ((n + 1) * g2 + 6) * (n - 1) / ((n - 2) * (n - 3))
    return (big_g1 ** 2 + 1) / (big_g2 + 3 * (n - 1) ** 2 / ((n - 2) * (n - 3)))


def largest_gap(values):
    """(salto relativo à mediana, separação) do maior salto entre valores ordenados vizinhos com pelo menos max(2, n/10)
    valores de cada lado (um valor isolado na ponta não forma um segundo grupo); separação = salto / desvio-padrão
    combinado dos dois grupos que ele separa. (None, None) sem valores suficientes."""
    xs = sorted(values)
    n = len(xs)
    side = max(2, n // 10)
    if n < 2 * side:
        return None, None
    gaps = [xs[i + 1] - xs[i] for i in range(n - 1)]
    best = max(range(side - 1, n - side), key=lambda i: gaps[i])
    groups = (xs[:best + 1], xs[best + 1:])
    within = sum((x - statistics.fmean(g)) ** 2 for g in groups for x in g)
    pooled = math.sqrt(within / (n - 2)) if n > 2 else 0.0
    median_time = statistics.median(xs)
    rel = gaps[best] / median_time if median_time else None
    separation = gaps[best] / pooled if pooled > 0 else (math.inf if gaps[best] > 0 else None)
    return rel, separation


def bimodality(values):
    """Indicadores de bimodalidade de um conjunto de tempos e se pedem inspeção (ver o cabeçalho)."""
    rel, separation = largest_gap(values)
    suspect = bool(separation is not None and separation >= SEPARATION_LIMIT and rel is not None and rel >= GAP_REL_LIMIT)
    return {"bc": bimodality_coefficient(values), "gap_rel": rel, "separation": separation, "suspect": suspect}


# ---------------------------------------------------------------- resumo e achados
def worst(*values):
    present = [v for v in values if v is not None]
    return max(present) if present else None


def accuracy_values(r):
    """(erro L2 relativo, erro máximo relativo ao máximo da referência, valor da métrica do critério) da execução: no
    Fletcher, o pior de p e q, no domínio físico (DEC-046) ou, nos dados anteriores a ela, na malha inteira; no
    HotSpot3D, o erro máximo absoluto (K) é a métrica do critério."""
    l2 = worst(number(r.get("acc_relative_l2_error")), number(r.get("acc_q_relative_l2_error")))
    rel = worst(number(r.get("acc_max_abs_error_rel_reference_max")), number(r.get("acc_q_max_abs_error_rel_reference_max")))
    if r["application"] == "fletcher":
        crit = worst(number(r.get("acc_max_abs_error_rel_running_plane_max_interior")),
                     number(r.get("acc_q_max_abs_error_rel_running_plane_max_interior")))
        if crit is None:
            crit = worst(number(r.get("acc_max_abs_error_rel_running_plane_max")),
                         number(r.get("acc_q_max_abs_error_rel_running_plane_max")))
    else:
        crit = number(r.get("acc_max_abs_error"))
    return l2, rel, crit


def median_or_none(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def counter_text(values):
    return "; ".join(f"{k}: {v}" for k, v in sorted(collections.Counter(v for v in values if v).items()))


def checksum_summary(valid, stochastic):
    """(checksums distintos, sementes distintas, se o padrão é o esperado): determinística, um checksum só nas 10
    execuções; SR, um checksum por semente (sementes diferentes, resultados diferentes)."""
    sums = {r["final_checksum"] for r in valid if r.get("final_checksum")}
    seeds = {r.get("rounding_seed") for r in valid if r.get("final_checksum")}
    if not sums:
        return 0, len(seeds), None
    per_seed = collections.defaultdict(set)
    for r in valid:
        if r.get("final_checksum"):
            per_seed[r.get("rounding_seed")].add(r["final_checksum"])
    if stochastic:
        expected = all(len(s) == 1 for s in per_seed.values()) and len(sums) == len(per_seed)
    else:
        expected = len(sums) == 1
    return len(sums), len(seeds), expected


def strategy_summary(group, attempts, reps, evolution, info):
    """Uma linha de estrategias.csv: o grupo são as execuções escolhidas de um nó, aplicação e estratégia; attempts, todas
    as tentativas delas, para os motivos das inválidas (também as refeitas depois com sucesso)."""
    first = group[0]
    valid = [r for r in group if truth(r.get("valid"))]
    accuracy = [r for r in valid if truth(r.get("accuracy"))]
    stochastic = bool(info.get("stochastic"))
    distinct, seeds, expected = checksum_summary(valid, stochastic)
    times = [number(r.get("kernel_time_per_sim_s")) for r in valid]
    time = describe(times)
    run_shape = bimodality([t for t in times if t is not None])
    pooled = [number(x["kernel_s"]) for x in reps]
    pooled = [t for t in pooled if t is not None]
    rep_shape = bimodality(pooled)
    per_run = collections.Counter(x["run_order"] for x in reps)
    acc = [accuracy_values(r) for r in accuracy]
    criterion = [truth(r.get("acc_criterion_pass")) for r in accuracy if r.get("acc_criterion_pass") not in ("", None)]
    match = [truth(r.get("acc_checksum_match")) for r in accuracy if r.get("acc_checksum_match") not in ("", None)]
    nonfinite = [number(r.get(k)) for r in valid for k in ("output_nonfinite_count", "acc_nonfinite_candidate",
                                                           "acc_q_nonfinite_candidate")]
    errors = [number(e.get("relative_l2_error")) for e in evolution]
    last_step = max((number(e["step"]) or 0 for e in evolution), default=None)
    final = [number(e.get("relative_l2_error")) for e in evolution if (number(e["step"]) or 0) == last_step]
    return {
        "node": first["node"], "application": first["application"], "precision": first["precision"],
        "workload_id": first["workload_id"], "familia": info.get("family", ""), "estocastica": stochastic,
        "linhas": len(group), "validas": len(valid), "tentativas": sum(int(r["attempts"]) for r in group),
        "resultados_declarados": sum(r.get("status") in DECLARED_OUTCOMES for r in group),
        "situacoes": counter_text(r.get("status") for r in group),
        "motivos_invalidos": counter_text(reason for r in attempts if not truth(r.get("valid"))
                                          for reason in (r.get("invalid_reasons") or r.get("status") or "").split(";")),
        "contaminadas": sum(truth(r.get("contaminated")) for r in group),
        "fora_da_trava": sum(r.get("sm_clock_as_expected") in ("False", "false", "0") for r in group),
        "checksums_distintos": distinct, "sementes": seeds, "checksum_esperado": expected,
        "simulacao_extra_igual": all(match) if match else None,
        "criterio_aprovadas": sum(criterion), "criterio_avaliadas": len(criterion),
        "erro_l2_rel": median_or_none([a[0] for a in acc]), "erro_max_rel": median_or_none([a[1] for a in acc]),
        "erro_criterio": median_or_none([a[2] for a in acc]),
        "erro_l2_rel_final_evolucao": median_or_none(final), "erro_l2_rel_max_evolucao": worst(*errors),
        "evolucao_ok": all(r.get("evolution_status") == "ok" for r in accuracy) if accuracy else None,
        "nao_finitos_max": worst(*nonfinite),
        "tempo_mediana_s": time.get("median"), "tempo_media_s": time.get("mean"), "tempo_dp_s": time.get("sd"),
        "tempo_cv": time.get("cv"), "tempo_min_s": time.get("min"), "tempo_max_s": time.get("max"),
        "tempo_total_mediana_s": median_or_none([number(r.get("time_total_s")) for r in valid]),
        "processo_mediana_s": median_or_none([number(r.get("runner_wall_s")) for r in valid]),
        "repeticoes_por_execucao": statistics.median(per_run.values()) if per_run else None,
        "repeticoes_total": len(pooled),
        "bc_execucoes": run_shape["bc"], "salto_execucoes": run_shape["gap_rel"],
        "separacao_execucoes": run_shape["separation"], "bimodal_execucoes": run_shape["suspect"],
        "bc_repeticoes": rep_shape["bc"], "salto_repeticoes": rep_shape["gap_rel"],
        "separacao_repeticoes": rep_shape["separation"], "bimodal_repeticoes": rep_shape["suspect"],
    }


def add_ratios(summary):
    """Razão da mediana do tempo de cada estratégia contra a do FP32 e a do FP64 no mesmo nó e aplicação."""
    base = {(s["node"], s["application"], s["precision"]): s["tempo_mediana_s"] for s in summary}
    for s in summary:
        for ref in ("fp32", "fp64"):
            denominator = base.get((s["node"], s["application"], ref))
            s[f"razao_{ref}"] = s["tempo_mediana_s"] / denominator if s["tempo_mediana_s"] and denominator else None
    return summary


def summarize(chosen, attempts, reps, evolution):
    info = registry()
    by_attempts = collections.defaultdict(list)
    for r in attempts:
        by_attempts[(r["node"], r["application"], r["precision"])].append(r)
    by_reps = collections.defaultdict(list)
    for x in reps:
        by_reps[(x["node"], x["application"], x["precision"])].append(x)
    by_evo = collections.defaultdict(list)
    for e in evolution:
        by_evo[(e["node"], e["application"], e["precision"])].append(e)
    groups = collections.defaultdict(list)
    for r in chosen:
        groups[(r["node"], r["application"], r["precision"])].append(r)
    summary = [strategy_summary(g, by_attempts[k], by_reps[k], by_evo[k], info.get((k[1], k[2]), {}))
               for k, g in sorted(groups.items())]
    return add_ratios(summary)


def fmt(x, digits=3):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.{digits}g}"
    return str(x)


def bimodal_evidence(s, kind):
    return (f"dois grupos separados por {fmt(100 * s[f'salto_{kind}'])}% da mediana, "
            f"{fmt(s[f'separacao_{kind}'])} desvios-padrão de dentro dos grupos; coeficiente de Sarle {fmt(s[f'bc_{kind}'])}")


FINDING_RULES = (  # (tipo, ação, condição, evidência) sobre uma linha de estrategias.csv
    ("sem execução válida", "corrigir", lambda s: s["validas"] == 0 and s["resultados_declarados"] < s["linhas"],
     lambda s: s["situacoes"] or s["motivos_invalidos"]),
    ("resultado declarado pela estratégia", "registrar", lambda s: s["resultados_declarados"] > 0,
     lambda s: s["situacoes"]),
    ("tentativas inválidas", "inspecionar", lambda s: s["tentativas"] > s["validas"] and s["validas"] > 0,
     lambda s: f"{s['tentativas'] - s['validas']} de {s['tentativas']}: {s['motivos_invalidos'] or s['situacoes']}"),
    ("estado final não determinístico", "corrigir", lambda s: s["checksum_esperado"] is False and not s["estocastica"],
     lambda s: f"{s['checksums_distintos']} checksums distintos em {s['validas']} execuções"),
    ("SR sem o padrão esperado entre sementes", "inspecionar", lambda s: s["checksum_esperado"] is False and s["estocastica"],
     lambda s: f"{s['checksums_distintos']} checksums distintos para {s['sementes']} sementes"),
    ("simulação extra difere da medida", "corrigir", lambda s: s["simulacao_extra_igual"] is False,
     lambda s: "o checksum da simulação com amostras difere do da simulação medida"),
    ("evolução do erro incompleta", "corrigir", lambda s: s["evolucao_ok"] is False,
     lambda s: "evolution_status diferente de ok numa linha de acurácia"),
    ("valores não finitos", "inspecionar", lambda s: (s["nao_finitos_max"] or 0) > 0,
     lambda s: f"até {fmt(s['nao_finitos_max'])} valores não finitos no estado final"),
    ("acima do critério de aceitação", "registrar", lambda s: s["criterio_avaliadas"] > s["criterio_aprovadas"],
     lambda s: f"{s['criterio_avaliadas'] - s['criterio_aprovadas']} de {s['criterio_avaliadas']} reprovadas; "
               f"métrica do critério {fmt(s['erro_criterio'])}"),
    ("suspeita de bimodalidade entre execuções", "inspecionar", lambda s: s["bimodal_execucoes"],
     lambda s: bimodal_evidence(s, "execucoes")),
    ("suspeita de bimodalidade nas repetições", "inspecionar", lambda s: s["bimodal_repeticoes"],
     lambda s: bimodal_evidence(s, "repeticoes")),
    ("variação alta do tempo", "inspecionar", lambda s: (s["tempo_cv"] or 0) > CV_LIMIT,
     lambda s: f"CV {fmt(100 * s['tempo_cv'])}% entre execuções"),
    ("mais lenta que o FP64", "inspecionar", lambda s: s["precision"] != "fp64" and (s["razao_fp64"] or 0) > 1,
     lambda s: f"{fmt(s['razao_fp64'])} vezes o tempo do FP64"),
    ("contaminação ou clock fora da trava", "inspecionar", lambda s: s["contaminadas"] or s["fora_da_trava"],
     lambda s: f"{s['contaminadas']} contaminadas, {s['fora_da_trava']} fora da trava"),
)


def findings(summary):
    out = []
    for s in summary:
        for kind, action, condition, evidence in FINDING_RULES:
            if condition(s):
                out.append({"node": s["node"], "application": s["application"], "precision": s["precision"],
                            "tipo": kind, "acao": action, "evidencia": evidence(s)})
    return sort_findings(out)


def sort_findings(found):
    """Primeiro o que pede correção, depois inspeção, por último o que é só registro."""
    order = {"corrigir": 0, "inspecionar": 1, "registrar": 2}
    return sorted(found, key=lambda f: (order[f["acao"]], f["tipo"], f["node"], f["application"], f["precision"]))


# ---------------------------------------------------------------- vídeos
def plane_reader(sample_dir, plane):
    """(manifesto, passo -> plano 2D) de uma pasta de amostras, pelo layout xy[ny][nx], xz[nz][nx], yz[nz][ny], volume."""
    sample_dir = Path(sample_dir)
    m = json.loads((sample_dir / "manifest.json").read_text())
    nx, ny, nz = int(m["nx"]), int(m["ny"]), int(m["nz"])
    start, shape = {"xy": (0, (ny, nx)), "xz": (nx * ny, (nz, nx)), "yz": (nx * ny + nx * nz, (nz, ny))}[plane]

    def get(step):
        values = read_values(str(sample_dir / f"step_{int(step):08d}.bin"), m["dtype"])
        return values[start:start + shape[0] * shape[1]].astype(np.float64).reshape(shape)
    return m, get


def color_scales(application, reference):
    """Escalas da referência FP64, as mesmas em todas as estratégias do nó e da aplicação: (valores, erro, mapa)."""
    peak = max(max(float(np.nanmax(np.abs(frame))) for frame in reference), 1e-20)
    error = LogNorm(max(peak * 1e-12, 1e-20), max(peak, 1e-10))
    if application == "fletcher":
        return SymLogNorm(linthresh=max(peak * 1e-4, 1e-20), vmin=-peak, vmax=peak), error, "RdBu_r"
    low = min(float(np.nanmin(frame)) for frame in reference)
    return Normalize(vmin=low, vmax=max(peak, low + 1e-12)), error, "inferno"


def symlog_ticks(norm, decades=4):
    """Marcas da escala simétrica: zero e até `decades` potências de dez de cada lado, todas acima do trecho linear (as de
    dentro dele ficavam coladas ao zero e os rótulos se sobrepunham)."""
    top = math.floor(math.log10(norm.vmax))
    low = max(math.ceil(math.log10(norm.linthresh)), top - decades + 1)
    powers = [10.0 ** k for k in range(low, top + 1)]
    return [-p for p in reversed(powers)] + [0.0] + powers


def render_video(task):
    """Um GIF: FP64, a estratégia e |diferença|, nos passos amostrados nas duas execuções. Devolve o caminho gravado."""
    ref_dir, run_dir, application, field, label, dest = task
    plane = PLANES[application]
    rm, rget = plane_reader(ref_dir, plane)
    cm, cget = plane_reader(run_dir, plane)
    if any(int(cm[k]) != int(rm[k]) for k in ("nx", "ny", "nz")):
        raise ValueError(f"malhas diferentes entre {ref_dir} e {run_dir}")
    steps = sorted(set(map(int, cm["steps"])) & set(map(int, rm["steps"])))
    if not steps:
        raise ValueError(f"nenhum passo amostrado em comum entre {ref_dir} e {run_dir}")
    reference = [rget(s) for s in steps]
    norm, error_norm, cmap_name = color_scales(application, reference)
    symbol = SYMBOL[field]
    fig, axes = plt.subplots(1, 3, figsize=(10.2, 3.5), layout="constrained")
    fig.set_facecolor("#f8fafc")
    images = []
    for ax, title, n, cmap in zip(axes, ("FP64", label, f"|{symbol} − {symbol}64|"), (norm, norm, error_norm),
                                  (cmap_name, cmap_name, "magma")):
        ax.set_title(title, fontsize=11)
        ax.set_xticks([])
        ax.set_yticks([])
        cm_ = plt.get_cmap(cmap).copy()
        cm_.set_bad("#ff00ff")  # não finitos em magenta
        images.append(ax.imshow(np.zeros_like(reference[0]), norm=n, cmap=cm_, origin="lower", interpolation="nearest"))
        bar = fig.colorbar(images[-1], ax=ax, fraction=0.045, pad=0.025)
        if isinstance(n, SymLogNorm):
            bar.set_ticks(symlog_ticks(n))
    frames = []
    dt = float(cm.get("dt") or 0)
    for step, ref in zip(steps, reference):
        cand = cget(step)
        diff = np.maximum(np.abs(cand - ref), error_norm.vmin)
        for image, data in zip(images, (ref, cand, diff)):
            image.set_data(np.ma.masked_invalid(data))
        fig.suptitle(f"{application} · {field} · plano {plane} · passo {step} · t = {step * dt:.4g} s", fontsize=11)
        fig.canvas.draw()
        frame = Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3].copy())
        frames.append(frame.convert("P", palette=Image.ADAPTIVE, colors=128))
    plt.close(fig)
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(dest, save_all=True, append_images=frames[1:], duration=FRAME_MS, loop=0, optimize=True)
    return str(dest)


def reference_dir(campaign, workload_id):
    """A pasta da referência FP64 da carga com recibo ok (a tentativa mais recente)."""
    base = Path(campaign) / "references" / workload_id
    attempts = sorted(base.glob("a*/receipt.json"), key=lambda p: int(p.parent.name[1:] or 0), reverse=True)
    for receipt in attempts:
        if json.loads(receipt.read_text()).get("status") == "ok":
            return receipt.parent
    return None


def sample_folder(run_dir, name):
    """A pasta das amostras guardadas de uma execução (fields/<nome>, ou <nome> se não foi movida), se tiver amostras."""
    for d in (Path(run_dir) / "fields" / name, Path(run_dir) / name):
        if (d / "manifest.json").exists() and any(d.glob("step_*.bin")):
            return d
    return None


def video_tasks(chosen, output, nodes=None):
    """Um GIF por campo das execuções válidas da réplica 1 que guardaram amostras, com a referência da campanha."""
    tasks = []
    for r in chosen:
        if r["replicate"] != "1" or not truth(r.get("valid")) or (nodes and r["node"] not in nodes):
            continue
        reference = reference_dir(r["_campaign"], r["workload_id"])
        for field, name in SAMPLE_FIELDS[r["application"]]:
            run_samples = sample_folder(Path(r["_campaign"]) / r["run_dir"], name)
            ref_samples = sample_folder(reference, name) if reference else None
            if run_samples and ref_samples:
                dest = Path(output) / "videos" / r["node"] / r["application"] / f"{r['precision']}-{field}.gif"
                tasks.append((str(ref_samples), str(run_samples), r["application"], field, r["precision"], str(dest)))
    return tasks


def render_videos(tasks, workers=1):
    """Grava os GIFs; um que falha vira achado, sem parar os demais. Devolve (gravados, falhas)."""
    done, failed = [], []
    if workers > 1:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(render_video, t): t for t in tasks}
            for future in concurrent.futures.as_completed(futures):
                record(future.result, futures[future], done, failed)
    else:
        for t in tasks:
            record(lambda t=t: render_video(t), t, done, failed)
    return sorted(done), failed


def record(call, task, done, failed):
    try:
        done.append(call())
    except Exception as error:  # noqa: BLE001 — um vídeo com problema não derruba os outros
        failed.append((task, f"{type(error).__name__}: {error}"))


# ---------------------------------------------------------------- figuras e página
def run_figures(output):
    """Gráficos em R (theme_article.R). Sem Rscript, a página sai sem eles, com o aviso."""
    rscript = shutil.which("Rscript")
    if not rscript:
        return "Rscript ausente: gráficos não gerados"
    p = subprocess.run([rscript, str(HERE / "strategy_validation_figures.R"), str(output)], capture_output=True, text=True,
                       timeout=1800)
    return "" if p.returncode == 0 else f"gráficos com erro (código {p.returncode}): {p.stderr.strip()[-2000:]}"


def table_html(rows, columns):
    head = "".join(f"<th>{html.escape(c)}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(fmt(r.get(c)))}</td>" for c in columns) + "</tr>" for r in rows)
    return f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


SUMMARY_VIEW = ["node", "application", "precision", "validas", "tentativas", "checksum_esperado", "criterio_aprovadas",
                "criterio_avaliadas", "erro_l2_rel", "nao_finitos_max", "tempo_mediana_s", "tempo_cv", "razao_fp32",
                "repeticoes_por_execucao", "bimodal_execucoes", "bimodal_repeticoes"]


def write_page(output, consolidations, summary, found, videos, notes):
    output = Path(output)
    figures = sorted((output / "figuras").glob("*.png")) if (output / "figuras").exists() else []
    parts = ["<!doctype html><html lang=\"pt-BR\"><head><meta charset=\"utf-8\"><title>Validação das estratégias</title>",
             "<style>body{font:14px/1.45 system-ui,sans-serif;margin:24px;color:#14202b;background:#f8fafc}"
             "h1,h2{font-weight:600}.wrap{overflow-x:auto}table{border-collapse:collapse;font-size:12px}"
             "th,td{border:1px solid #cbd5e1;padding:3px 6px;text-align:left;white-space:nowrap}"
             "figure{display:inline-block;margin:6px;vertical-align:top}figure img{max-width:520px;width:100%}"
             "figcaption{font-size:12px}.note{color:#9a3412}</style></head><body>",
             "<h1>Validação das estratégias (DEC-045)</h1>",
             "<p>Consolidações: " + ", ".join(html.escape(str(c)) for c in consolidations) + "</p>"]
    parts += [f'<p class="note">{html.escape(n)}</p>' for n in notes if n]
    parts += ["<h2>Achados</h2>", table_html(found, FINDING_COLUMNS) if found else "<p>Nenhum achado.</p>",
              "<h2>Estratégias</h2>", table_html(summary, SUMMARY_VIEW), "<h2>Gráficos</h2>"]
    parts += [f'<figure><img src="{html.escape(str(f.relative_to(output)))}" alt="{html.escape(f.stem)}">'
              f"<figcaption>{html.escape(f.stem)}</figcaption></figure>" for f in figures] or ["<p>Sem gráficos.</p>"]
    parts.append("<h2>Vídeos</h2>")
    parts += [f'<figure><img src="{html.escape(str(Path(v).relative_to(output)))}" alt="{html.escape(Path(v).stem)}">'
              f"<figcaption>{html.escape(str(Path(v).relative_to(output / 'videos')))}</figcaption></figure>"
              for v in videos] or ["<p>Sem vídeos.</p>"]
    parts.append("</body></html>")
    (output / "index.html").write_text("\n".join(parts), encoding="utf-8")


# ---------------------------------------------------------------- principal
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("consolidations", nargs="+", help="pastas de shards.py consolidate --into")
    ap.add_argument("--output", required=True)
    ap.add_argument("--no-videos", action="store_true")
    ap.add_argument("--video-nodes", help="só os vídeos destes nós (separados por vírgula)")
    ap.add_argument("--workers", type=int, default=1, help="processos para os vídeos")
    ap.add_argument("--no-figures", action="store_true")
    a = ap.parse_args(argv)
    output = Path(a.output)
    output.mkdir(parents=True, exist_ok=True)
    attempts = load_runs(a.consolidations)
    chosen = select_attempts(attempts)
    reps = repetition_times(chosen)
    evolution = evolution_rows(a.consolidations, chosen)
    summary = summarize(chosen, attempts, reps, evolution)
    found = findings(summary)
    videos, notes = [], []
    if not a.no_videos:
        nodes = set(a.video_nodes.split(",")) if a.video_nodes else None
        videos, failed = render_videos(video_tasks(chosen, output, nodes), a.workers)
        found = sort_findings(found + [{"node": Path(t[5]).parent.parent.name, "application": t[2], "precision": t[4],
                                        "tipo": "vídeo não gerado", "acao": "inspecionar", "evidencia": f"{t[1]}: {error}"}
                                       for t, error in failed])
    write_csv(output / "execucoes.csv", chosen, RUN_COLUMNS)
    write_csv(output / "repeticoes.csv", reps, REPETITION_COLUMNS)
    write_csv(output / "evolucao.csv", evolution, EVOLUTION_COLUMNS)
    write_csv(output / "estrategias.csv", summary, list(summary[0]))
    write_csv(output / "achados.csv", found, FINDING_COLUMNS)
    if not a.no_figures:
        notes.append(run_figures(output))
    write_page(output, a.consolidations, summary, found, videos, notes)
    print(f"{len(chosen)} execuções, {len(summary)} combinações de nó, aplicação e estratégia, {len(found)} achados, "
          f"{len(videos)} vídeos -> {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
