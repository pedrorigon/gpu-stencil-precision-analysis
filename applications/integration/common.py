"""Funções compartilhadas pelos scripts da Fase 1 (controle e coleta).

Python 3.10+ with ReproHPC for process supervision, placement and provenance primitives.
Nenhuma característica de GPU é suposta: dispositivo, UUID e processos concorrentes são consultados.
"""
import csv
import datetime
import json
import math
import os
from pathlib import Path
import platform as _platform
import re
import socket
import struct
import subprocess

from reprohpc.api import (
    Placement, run_process as execute_process, sha256, write_json,
)
from reprohpc.contrib.nvidia import (
    gpu_compute_apps as compute_apps, gpu_device_uuid as device_uuid,
)
from reprohpc.adapters.nvidia import gpu_query, gpu_temperature

import strategy_registry as registry

ROOT = str(Path(__file__).resolve().parents[2])
APPLICATIONS = ("fletcher", "hotspot3d")
REFERENCE = "fp64"
OUTPUT_PATHS = ("experiments-raw-output", "experiments-results")

# Ambiente fixado para os processos medidos: formato numérico independente de locale, índices CUDA na
# mesma ordem do nvidia-smi/NVML (barramento PCI) e módulos CUDA carregados na inicialização do contexto,
# fora da região medida (o carregamento sob demanda é o padrão desde o CUDA 12.2).
BASE_ENV = {"LC_ALL": "C", "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_MODULE_LOADING": "EAGER"}


def load_average_1m():
    """Carga média do host em 1 min, antes de uma execução (ruído do sistema); vazio se indisponível."""
    try:
        with open("/proc/loadavg") as f:
            return f.read().split()[0]
    except OSError:
        return ""


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_json(path):
    with open(path) as f:
        return json.load(f)


def append_csv_row(path, row):
    """Acrescenta uma linha a um CSV, com o cabeçalho na primeira vez, e força o disco antes de voltar: a linha de uma
    execução terminada não se perde numa queda do nó. Colunas que não existem no cabeçalho são ignoradas."""
    exists = os.path.exists(path) and os.path.getsize(path) > 0
    if exists:
        with open(path, newline="") as f:
            fieldnames = next(csv.reader(f))
    else:
        fieldnames = list(row.keys())
    with open(path, "a", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        if not exists:
            wr.writeheader()
        wr.writerow(row)
        f.flush()
        os.fsync(f.fileno())


def run_env(extra=None):
    env = dict(os.environ)
    env.update(BASE_ENV)
    env.update(extra or {})
    return env


def node_name():
    """Nome curto do nó, como `hostname -s`."""
    return socket.gethostname().split(".")[0]


def controls_status(device):
    """Read the host control evidence provided by the allocation worker."""
    record = os.environ.get("REPROHPC_CONTROL_RECORD")
    return load_json(record) if record else {}


def workload_catalogs(root=ROOT):
    return sorted((Path(root) / "applications").glob("*/workloads/*.csv"))


def load_workloads(paths):
    """Workloads de um ou mais catálogos, por workload_id (único entre catálogos)."""
    out = {}
    for path in paths:
        for w in read_csv(path):
            if w["workload_id"] in out:
                raise SystemExit(f"workload_id repetido entre catálogos: {w['workload_id']} ({path})")
            if w.get("application") not in APPLICATIONS:
                raise SystemExit(f"aplicação desconhecida em {path}: {w.get('application')}")
            out[w["workload_id"]] = w
    return out


def executable(build_dir, application, precision):
    """Binário de uma implementação: o HotSpot3D escolhe a estratégia por opção; o Fletcher tem um binário por
    política de precisão (FLETCHER_PRECISION; CMakeLists.txt), fp32 sendo o controle. O catálogo pode apontar outro
    binário para a implementação (esquema /3; strategy_registry.invocation)."""
    if application == "hotspot3d":
        return os.path.join(build_dir, "hotspot3d")
    binary, _ = registry.invocation(application, precision)
    return os.path.join(build_dir, "fletcher" if binary == "fp32" else f"fletcher_{binary}", "fletcher_CUDA")


def workload_args(w):
    """Argumentos de linha de comando do HotSpot3D para um workload do catálogo."""
    args = ["--nx", w["nx"], "--ny", w["ny"], "--nz", w["nz"], "--steps", w["steps"], "--input", w["input"]]
    if w.get("block_x") is not None:  # DEC-083; sem forma explícita, o binário usa a do original (64x4)
        args += ["--block-x", w["block_x"], "--block-y", w["block_y"]]
    if w.get("dt_scale"):
        args += ["--dt-scale", w["dt_scale"]]
    if w["input"] == "synthetic":
        args += ["--seed", w["seed"]]
    elif w["input"] == "rodinia":
        args += ["--temp-file", os.path.join(ROOT, w["temp_file"]), "--power-file", os.path.join(ROOT, w["power_file"])]
    return [str(a) for a in args]


def fletcher_args(w):
    """Argumentos posicionais do Fletcher original (TYPE NX NY NZ BORDER DX DY DZ DT TMAX BLOCK_X BLOCK_Y) e,
    se o workload definir um meio (vp,eps,delta,theta,phi), --medium; sem ele, o meio do original. Com
    snapshot_copies = 1, as cópias periódicas do instantâneo para o host do laço original (DEC-019)."""
    args = ["TTI", w["nx"], w["ny"], w["nz"], w["absorb"], w["dx"], w["dy"], w["dz"], w["dt"], w["tmax"],
            w["block_x"], w["block_y"]]
    if w.get("medium"):
        args += ["--medium", w["medium"]]
    if (w.get("snapshot_copies") or "").strip().lower() in ("1", "true", "yes"):
        args += ["--snapshot-copies"]
    return [str(a) for a in args]


BLOCK_POLICIES = ("original", "tuned")


def gpu_name(uuid):
    return gpu_query(("name",), uuid)[0]["name"]


def shaped_workload(workload, row, policy="original", gpu=None, catalog=None):
    """DEC-083: a forma do bloco de um tratamento. Um fator block_shape a nomeia; a política tuned lê a escolha
    congelada da GPU para a estratégia; a política original mantém a do código. Devolve o workload e o registro."""
    catalog = catalog or load_json(os.path.join(ROOT, "applications/integration/block-shapes.json"))
    app = workload["application"]
    grid = {item["id"] for item in catalog["grid"][app]}
    factor = (row.get("block_shape") or "").strip()
    if policy not in BLOCK_POLICIES:
        raise ValueError(f"política de bloco desconhecida: {policy}")
    if factor and policy != "original":
        raise ValueError("um fator block_shape dispensa a política tuned")
    if factor:
        shape, source = factor, "factor"
    elif policy == "tuned":
        shape, source = catalog["tuned"].get(gpu or "", {}).get(app, {}).get(row["strategy_id"]), "tuned"
        if not shape:
            raise ValueError(f"sem forma ajustada para {app}/{row['strategy_id']} em {gpu!r}")
    else:
        return workload, {"block_shape": catalog["original"][app], "block_source": "original"}
    if shape not in grid:
        raise ValueError(f"forma de bloco fora da grade de {app}: {shape}")
    block_x, block_y = (int(part) for part in shape.split("x"))
    return dict(workload, block_x=block_x, block_y=block_y), {"block_shape": shape, "block_source": source}


def command(build_dir, w, precision, outdir, run_id, device, mode="benchmark", nvml_ms=20, warmup_ms=0,
            host_memory=None, extra=()):
    """Linha de comando de uma execução instrumentada (mesmas opções nomeadas nas duas aplicações).
    host_memory (pinned|pageable; DEC-023) só existe no HotSpot3D; o Fletcher mantém a memória do original."""
    exe = executable(build_dir, w["application"], precision)
    binary, arguments = registry.invocation(w["application"], precision)  # A1 e C2: formatos lógicos por opção
    opts = ["--output-dir", outdir, "--run-id", run_id, "--device", str(device), "--mode", mode,
            "--nvml-interval-ms", str(nvml_ms)]
    if w["application"] == "hotspot3d":
        cmd = [exe, "--precision", binary, *workload_args(w), *opts]
        if host_memory:
            cmd += ["--host-memory", host_memory]
    else:
        cmd = [exe, *fletcher_args(w), *opts]
    if mode == "benchmark" and warmup_ms > 0:  # DEC-020: região medida no regime de carga sustentada
        cmd += ["--warmup-ms", str(warmup_ms)]
    return cmd + list(arguments) + [str(a) for a in extra]


def run_process(cmd, run_dir, timeout_s, env, cpus=None):
    """Keep the campaign record schema while using ReproHPC process supervision."""
    record = execute_process(cmd, run_dir, timeout_s, env, placement=Placement(cpus))
    record.pop("interrupted")
    return record


def state_descriptor(state_path):
    """Descritor stencil_state/1 gravado ao lado do estado (<base>.json): dtype, escala/deslocamento, forma."""
    return load_json(os.path.splitext(state_path)[0] + ".json")


def workload_steps(w):
    """Passos da simulação como o binário os calcula: no HotSpot3D, a coluna steps; no Fletcher, ceil(tmax/dt) em float
    (main.cpp lê os dois com atof num float e divide em float), que pode diferir da divisão em double."""
    if w["application"] == "hotspot3d":
        return int(w["steps"])
    def f32(x):
        return struct.unpack("f", struct.pack("f", float(x)))[0]
    return math.ceil(f32(f32(w["tmax"]) / f32(w["dt"])))


def compare_flat(build_dir, ref, ref_dtype, cand, cand_dtype, out_json):
    """Métricas do stencil_compare entre dois vetores (amostras do campo: planos e volume em sequência), sem forma."""
    cmd = [os.path.join(build_dir, "stencil_compare"), "--reference", ref, "--reference-dtype", ref_dtype,
           "--candidate", cand, "--candidate-dtype", cand_dtype, "--output", out_json]
    p = subprocess.run(cmd, capture_output=True, text=True, env=run_env())
    if p.returncode != 0:
        return {"error": p.stderr.strip() or f"stencil_compare código {p.returncode}"}
    return load_json(out_json)


def compare_states(build_dir, ref, cand, out_json, reference_scale=None, *, candidate_scale=None):
    """Métricas de acurácia (stencil_compare) entre dois estados; formato, escala, deslocamento e forma vêm dos
    descritores. As escalas opcionais dividem a amplitude de estados sem codificação (DEC-024 e DEC-050)."""
    try:
        dr, dc = state_descriptor(ref), state_descriptor(cand)
    except (OSError, ValueError) as e:
        return {"error": f"descritor do estado ausente ou inválido: {e}"}
    if [dr.get(k) for k in ("nx", "ny", "nz")] != [dc.get(k) for k in ("nx", "ny", "nz")]:
        return {"error": "formas diferentes entre referência e candidato"}
    border = dc.get("interior_border")
    if border is not None and dr.get("interior_border", border) != border:
        return {"error": "bordas diferentes entre referência e candidato"}
    cmd = [os.path.join(build_dir, "stencil_compare"), "--reference", ref, "--reference-dtype", dr["dtype"],
           "--candidate", cand, "--candidate-dtype", dc["dtype"], "--shape", f"{dc['nx']},{dc['ny']},{dc['nz']}",
           "--output", out_json]
    if border:  # Fletcher: o critério de aceitação no domínio físico, sem halo e camada absorvente (DEC-046)
        cmd += ["--interior-border", str(int(border))]
    for side, d, scale in (("reference", dr, reference_scale), ("candidate", dc, candidate_scale)):
        if scale is not None:
            if "scale" in d:
                return {"error": f"{side}: estado já codificado com escala"}
            d = dict(d, scale=scale, offset=0.0)
        if "scale" in d:
            cmd += [f"--{side}-scale", repr(float(d["scale"])), f"--{side}-offset", repr(float(d["offset"]))]
    p = subprocess.run(cmd, capture_output=True, text=True, env=run_env())
    if p.returncode != 0:
        return {"error": p.stderr.strip() or f"stencil_compare código {p.returncode}"}
    return load_json(out_json)


def collect_environment(outdir, build_dir):
    """Record process and build facts inside the workload's software environment."""
    os.makedirs(outdir, exist_ok=True)
    write_json(os.path.join(outdir, "container.json"), {
        "observed_utc": utcnow(), "affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "software": environment_identity(), "build": build_git_info(build_dir),
        "host_controls": controls_status(0),
    })


def git_state():
    """Commit e estado da árvore: arquivos versionados alterados ou não versionados (fora das saídas, ignorados
    os do .gitignore) tornam a árvore "suja" — um fonte novo não versionado também entra no build (DEC-026)."""
    def git(*a):
        p = subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)
        return p.stdout.rstrip() if p.returncode == 0 else None
    status = git("status", "--porcelain", "--untracked-files=all", "--", ".",
                 *[f":(exclude){d}" for d in OUTPUT_PATHS])
    changes = status.splitlines() if status else []
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(changes) if status is not None else None,
            "changes": changes[:200], "n_changes": len(changes)}


def build_git_info(build_dir):
    """Commit e estado registrados no build (generated/git_info.hpp, applications/cmake/write_git_info.cmake)."""
    info = {}
    try:
        with open(os.path.join(build_dir, "generated", "git_info.hpp")) as f:
            for line in f:
                m = re.match(r"#define STENCIL_GIT_(COMMIT|DIRTY) (.*)", line.strip())
                if m:
                    info[m.group(1).lower()] = m.group(2).strip('"')
    except OSError:
        return None
    return {"commit": info.get("commit"), "dirty": info.get("dirty") == "1"}


def environment_identity():
    """Identidade do ambiente de software (DEC-018): flake.lock (revisão do nixpkgs), shell Nix e contêiner."""
    ident = {"stencil_env_tag": os.environ.get("STENCIL_ENV_TAG"), "in_nix_shell": os.environ.get("IN_NIX_SHELL"),
             "stencil_image": os.environ.get("STENCIL_IMAGE"),
             # ID da imagem do contêiner (podman image inspect), passado pela sessão do PCAD (DEC-041, achado P2).
             "image_id": os.environ.get("REPROHPC_IMAGE_ID") or None,
             "container": next((k for k in ("APPTAINER_CONTAINER", "SINGULARITY_CONTAINER", "container")
                                if os.environ.get(k)), None)}
    for name in ("flake.nix", "flake.lock"):
        path = os.path.join(ROOT, name)
        ident[name.replace(".", "_") + "_sha256"] = sha256(path) if os.path.exists(path) else None
    try:
        locked = load_json(os.path.join(ROOT, "flake.lock"))["nodes"]["nixpkgs"]["locked"]
        ident["nixpkgs"] = {k: locked.get(k) for k in ("owner", "repo", "rev", "narHash", "lastModified")}
    except (OSError, ValueError, KeyError):
        ident["nixpkgs"] = None
    return ident
