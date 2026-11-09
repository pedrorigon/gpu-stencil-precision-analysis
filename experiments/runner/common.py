"""Funções compartilhadas pelos scripts da Fase 1 (controle e coleta).

Somente biblioteca padrão (Python >= 3.8), para rodar em nós de cluster sem dependências extras.
Nenhuma característica de GPU é suposta: dispositivo, UUID e processos concorrentes são consultados.
"""
import csv
import datetime
import hashlib
import json
import os
import re
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Estratégias de precisão implementadas por aplicação (DEC-004; --help do HotSpot3D, precision.hpp do Fletcher).
# A referência das métricas de acurácia é sempre fp64, executada no mesmo nó.
PRECISIONS = {
    "hotspot3d": ("fp64", "fp32", "fp16s", "bf16s", "fp16", "fp16a32", "bf16", "bf16a32", "fp8e4m3s", "fp8e5m2s",
                  # Estendidas (DEC-028): d = forma de incremento, sr = arredondamento estocástico, q = ponto fixo.
                  "fp32d", "fp32dsr", "fp16d", "fp16dsr", "bf16d", "bf16dsr", "fp8e4m3d", "fp8e4m3dsr", "fp8e5m2d", "fp8e5m2dsr",
                  "fp7e3m3d", "fp7e3m3dsr", "fp6e2m3d", "fp6e2m3dsr", "fp6e3m2d", "fp6e3m2dsr", "fp5e2m2d", "fp5e2m2dsr",
                  "fp5e3m1d", "fp5e3m1dsr", "fp4e2m1d", "fp4e2m1dsr", "q32d", "q16d", "q16dsr", "q12dsr", "q8d", "q8dsr",
                  "q6dsr", "q5dsr", "q4dsr", "oz64"),
    "fletcher": ("fp64", "fp32", "fp16s", "bf16s", "bf16",
                 "fp8e4m3s", "fp8e5m2s", "fp32mbf16", "fp16smbf16", "bf16smbf16", "fp16ssr", "bf16ssr",
                 # Segunda leva (DEC-028): z = com escala estática, sr = estocástico, q = ponto fixo, dw32 = FP64 emulado.
                 "fp8e4m3z", "fp8e4m3zsr", "fp8e5m2z", "fp8e5m2zsr", "fp7e3m3z", "fp7e3m3zsr", "fp6e2m3z", "fp6e2m3zsr", "fp6e3m2z",
                 "fp6e3m2zsr", "fp5e2m2z", "fp5e2m2zsr", "fp5e3m1z", "fp5e3m1zsr", "fp4e2m1z", "fp4e2m1zsr", "q32", "q16", "q16sr",
                 "q12sr", "q8", "q8sr", "q6sr", "q5sr", "q4sr", "dw32"),
}
REFERENCE = "fp64"
# DEC-034: preserve historical `all` designs; opt in to the new numerical contract.
PRECISIONS_V2 = {
    "fletcher": ("bf16legacy", "fp32diff", "fp64diff", "bf16diff", "fp32nd", "fp16nd", "bf16nd", "fp16ndsr",
                 "i16q12", "i32q24", "i16q12sr", "emue4m3", "emue5m2", "emufp6", "emufp4",
                 "tc32control", "tc16", "tcbf16", "tce4m3", "tce5m2", "tcbf16x9", "tci8fp64", "tci8crt", "dp4afp64",
                 "bfp16tc16", "bfp8tc16", "bfp8tce4m3"),
    "hotspot3d": ("fp32t2", "fp32t4", "fp32dt2", "fp32dt4", "fp16c", "bf16c", "i16q12", "i32q24", "i16q12sr", "fp16res", "emue4m3", "emue5m2", "emufp6", "emufp4",
                  "tc16", "tcbf16", "tce4m3", "tce5m2", "tcbf16x9", "tci8fp64", "tci8crt", "dp4afp64"),
}
ALL_PRECISIONS = {app: PRECISIONS[app] + PRECISIONS_V2[app] for app in PRECISIONS}
# Bytes por elemento do estado gravado (armazenamento), para estimar disco.
STATE_BYTES = {"fp64": 8, "fp32": 4, "fp8e4m3s": 1, "fp8e5m2s": 1}
# Saídas das campanhas e da análise: não contam para o estado "limpo" da árvore (DEC-026).
OUTPUT_PATHS = ("data", "results")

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


def sha256(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_json(path):
    with open(path) as f:
        return json.load(f)


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def run_env(extra=None):
    env = dict(os.environ)
    env.update(BASE_ENV)
    env.update(extra or {})
    return env


def nvidia_smi(args):
    try:
        p = subprocess.run(["nvidia-smi", *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    return (p.stdout if p.returncode == 0 else None), p.stderr


def device_uuid(index):
    """UUID do dispositivo `index` na ordem PCI (a mesma usada nos processos medidos)."""
    out, _ = nvidia_smi(["--query-gpu=index,uuid", "--format=csv,noheader"])
    if out is None:
        return None
    for line in out.strip().splitlines():
        i, uuid = [x.strip() for x in line.split(",", 1)]
        if int(i) == int(index):
            return uuid
    return None


def compute_apps(uuid):
    """Processos de computação no dispositivo (lista de dicts) ou None se a consulta falhar."""
    out, _ = nvidia_smi(["--query-compute-apps=gpu_uuid,pid,process_name,used_memory",
                         "--format=csv,noheader,nounits"])
    if out is None:
        return None
    apps = []
    for line in out.strip().splitlines():
        parts = [x.strip() for x in line.split(",")]
        if len(parts) >= 4 and (uuid is None or parts[0] == uuid):
            apps.append({"pid": parts[1], "name": parts[2], "used_mib": parts[3]})
    return apps


def wait_for_exclusive_gpu(uuid, policy, max_wait_s, poll_s, log):
    """Aplica a política de concorrência antes de uma execução medida.

    policy: "wait" (espera até max_wait_s e então segue sinalizando), "flag" (segue sinalizando) ou
    "abort" (interrompe). Devolve (apps_encontrados_na_ultima_consulta, segundos_esperados).
    """
    start = time.monotonic()
    while True:
        apps = compute_apps(uuid)
        if apps is None or not apps:
            return (apps, time.monotonic() - start)
        if policy == "abort":
            raise RuntimeError(f"GPU ocupada por outros processos: {apps}")
        waited = time.monotonic() - start
        if policy == "flag" or waited >= max_wait_s:
            return (apps, waited)
        log(f"  GPU ocupada por {[(a['pid'], os.path.basename(a['name'])) for a in apps]}; "
            f"aguardando ({waited:.0f}/{max_wait_s:.0f} s)")
        time.sleep(poll_s)


def _cpu_list(text):
    cpus = set()
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            cpus.update(range(int(a), int(b) + 1))
        elif part:
            cpus.add(int(part))
    return cpus


def gpu_local_cpus(index):
    """CPUs com afinidade à GPU `index` (coluna "CPU Affinity" de `nvidia-smi topo -m`) ou None."""
    out, _ = nvidia_smi(["topo", "-m"])
    if not out:
        return None
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", line) for line in out.splitlines()]
    header = next((line.split("\t") for line in lines if "CPU Affinity" in line), None)
    if header is None:
        return None
    col = [h.strip() for h in header].index("CPU Affinity")
    for line in lines:
        cols = line.split("\t")
        if cols and cols[0].strip() == f"GPU{index}" and len(cols) > col:
            try:
                return _cpu_list(cols[col])
            except ValueError:
                return None
    return None


def _core_of(cpu):
    base = f"/sys/devices/system/cpu/cpu{cpu}/topology/"
    try:
        with open(base + "physical_package_id") as f1, open(base + "core_id") as f2:
            return (f1.read().strip(), f2.read().strip())
    except OSError:
        return (str(cpu),)


def performance_cpus():
    """CPUs de desempenho de um processador híbrido (PMU cpu_core do kernel); vazio se ele não for híbrido."""
    try:
        with open("/sys/devices/cpu_core/cpus") as f:
            return _cpu_list(f.read())
    except OSError:
        return set()


def resolve_cpus(spec, device_index):
    """CPUs em que os processos medidos são fixados (sched_setaffinity), sem privilégios.

    spec: None/"none" (sem fixação), lista explícita, ou "auto": duas CPUs com afinidade à GPU, em núcleos
    físicos distintos (o processo tem a thread principal e a do amostrador NVML), evitando a CPU 0, que
    concentra interrupções e tarefas do sistema. Em processador híbrido, só núcleos de desempenho: os de
    eficiência são mais lentos e alteram o custo de lançamento dos kernels.
    """
    if spec in (None, "", "none"):
        return None
    if isinstance(spec, list):
        return sorted(int(c) for c in spec)
    allowed = os.sched_getaffinity(0)
    candidates = sorted(((gpu_local_cpus(device_index) or allowed) & allowed) - {0}) or sorted(allowed)
    candidates = sorted(performance_cpus() & set(candidates)) or candidates
    chosen, cores = [], set()
    for cpu in reversed(candidates):
        if _core_of(cpu) not in cores:
            cores.add(_core_of(cpu))
            chosen.append(cpu)
        if len(chosen) == 2:
            break
    return sorted(chosen)


def gpu_temperature(uuid):
    out, _ = nvidia_smi(["--query-gpu=uuid,temperature.gpu", "--format=csv,noheader,nounits"])
    for line in (out or "").strip().splitlines():
        u, temp = [x.strip() for x in line.split(",", 1)]
        if u == uuid:
            try:
                return int(temp)
            except ValueError:
                return None
    return None


def wait_for_temperature(uuid, max_c, max_wait_s, poll_s, log):
    """Temperatura da GPU antes de uma execução; com max_c, espera esfriar até max_c (no máximo max_wait_s).
    Devolve (temperatura, segundos_esperados)."""
    start = time.monotonic()
    temp = gpu_temperature(uuid)
    while max_c is not None and temp is not None and temp > max_c and time.monotonic() - start < max_wait_s:
        log(f"  GPU a {temp} °C; aguardando <= {max_c} °C")
        time.sleep(poll_s)
        temp = gpu_temperature(uuid)
    return temp, time.monotonic() - start


def controls_status(device):
    """Estado dos controles de hardware (environment/hpc_controls.sh status) como dicionário."""
    p = subprocess.run([os.path.join(ROOT, "environment", "hpc_controls.sh"), "status", "--gpu", str(device)],
                       capture_output=True, text=True, env=run_env())
    return dict(line.split("=", 1) for line in p.stdout.splitlines() if "=" in line)


def check_controls(status, expect):
    """Diferenças entre o estado observado e o esperado pela plataforma (chaves de hpc_controls.sh status)."""
    return [{"key": k, "expected": str(v), "actual": status.get(k)} for k, v in sorted(expect.items())
            if status.get(k) != str(v)]


def workload_catalogs():
    """Catálogos de workloads padrão: workloads/<aplicação>/workloads.csv e as malhas cúbicas (DEC-028)."""
    paths = [os.path.join(ROOT, "workloads", app, name) for app in PRECISIONS for name in ("workloads.csv", "workloads_cubic.csv")]
    return [p for p in paths if os.path.exists(p)]


def load_workloads(paths):
    """Workloads de um ou mais catálogos, por workload_id (único entre catálogos)."""
    out = {}
    for path in paths:
        for w in read_csv(path):
            if w["workload_id"] in out:
                raise SystemExit(f"workload_id repetido entre catálogos: {w['workload_id']} ({path})")
            if w.get("application") not in PRECISIONS:
                raise SystemExit(f"aplicação desconhecida em {path}: {w.get('application')}")
            out[w["workload_id"]] = w
    return out


def executable(build_dir, application, precision):
    """Binário de uma estratégia: o HotSpot3D escolhe a estratégia por opção; o Fletcher tem um binário por
    política de precisão (FLETCHER_PRECISION; CMakeLists.txt), fp32 sendo o controle."""
    if application == "hotspot3d":
        return os.path.join(build_dir, "hotspot3d")
    return os.path.join(build_dir, "fletcher" if precision == "fp32" else f"fletcher_{precision}", "fletcher_CUDA")


def workload_args(w):
    """Argumentos de linha de comando do HotSpot3D para um workload do catálogo."""
    args = ["--nx", w["nx"], "--ny", w["ny"], "--nz", w["nz"], "--steps", w["steps"], "--input", w["input"]]
    if (w.get("dt_scale") or "").strip():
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


def command(build_dir, w, precision, outdir, run_id, device, mode="benchmark", nvml_ms=20, warmup_ms=0,
            host_memory=None, extra=()):
    """Linha de comando de uma execução instrumentada (mesmas opções nomeadas nas duas aplicações).
    host_memory (pinned|pageable; DEC-023) só existe no HotSpot3D; o Fletcher mantém a memória do original."""
    exe = executable(build_dir, w["application"], precision)
    opts = ["--output-dir", outdir, "--run-id", run_id, "--device", str(device), "--mode", mode,
            "--nvml-interval-ms", str(nvml_ms)]
    if w["application"] == "hotspot3d":
        cmd = [exe, "--precision", precision, *workload_args(w), *opts]
        if host_memory:
            cmd += ["--host-memory", host_memory]
    else:
        cmd = [exe, *fletcher_args(w), *opts]
    if mode == "benchmark" and warmup_ms > 0:  # DEC-020: região medida no regime de carga sustentada
        cmd += ["--warmup-ms", str(warmup_ms)]
    return cmd + [str(a) for a in extra]


def run_process(cmd, run_dir, timeout_s, env, cpus=None):
    """Executa cmd gravando stdout/stderr em run_dir, fixado nas CPUs `cpus` (se dadas); nunca levanta
    exceção por falha do processo."""
    os.makedirs(run_dir, exist_ok=True)
    rec = {"command": cmd, "start_utc": utcnow(), "timed_out": False, "cpus": cpus}
    pin = (lambda: os.sched_setaffinity(0, cpus)) if cpus else None
    t0 = time.monotonic()
    with open(os.path.join(run_dir, "stdout.txt"), "w") as out, open(os.path.join(run_dir, "stderr.txt"), "w") as err:
        try:
            p = subprocess.run(cmd, stdout=out, stderr=err, env=env, timeout=timeout_s, preexec_fn=pin)
            rec["exit_code"] = p.returncode
        except subprocess.TimeoutExpired:
            rec["exit_code"] = None
            rec["timed_out"] = True
        except OSError as e:
            rec["exit_code"] = None
            rec["launch_error"] = str(e)
    rec["runner_wall_s"] = time.monotonic() - t0
    rec["end_utc"] = utcnow()
    return rec


def state_descriptor(state_path):
    """Descritor stencil_state/1 gravado ao lado do estado (<base>.json): dtype, escala/deslocamento, forma."""
    return load_json(os.path.splitext(state_path)[0] + ".json")


def compare_states(build_dir, ref, cand, out_json, reference_scale=None):
    """Métricas de acurácia (stencil_compare) entre dois estados; formato, escala, deslocamento e forma vêm dos
    descritores. reference_scale: escala extra da referência (valor = armazenado / escala; DEC-024)."""
    try:
        dr, dc = state_descriptor(ref), state_descriptor(cand)
    except (OSError, ValueError) as e:
        return {"error": f"descritor do estado ausente ou inválido: {e}"}
    if [dr.get(k) for k in ("nx", "ny", "nz")] != [dc.get(k) for k in ("nx", "ny", "nz")]:
        return {"error": "formas diferentes entre referência e candidato"}
    cmd = [os.path.join(build_dir, "stencil_compare"), "--reference", ref, "--reference-dtype", dr["dtype"],
           "--candidate", cand, "--candidate-dtype", dc["dtype"], "--shape", f"{dc['nx']},{dc['ny']},{dc['nz']}",
           "--output", out_json]
    if reference_scale is not None:
        if "scale" in dr:
            return {"error": "referência já codificada com escala"}
        dr = dict(dr, scale=reference_scale, offset=0.0)
    for side, d in (("reference", dr), ("candidate", dc)):
        if "scale" in d:
            cmd += [f"--{side}-scale", repr(float(d["scale"])), f"--{side}-offset", repr(float(d["offset"]))]
    p = subprocess.run(cmd, capture_output=True, text=True, env=run_env())
    if p.returncode != 0:
        return {"error": p.stderr.strip() or f"stencil_compare código {p.returncode}"}
    return load_json(out_json)


def collect_environment(outdir, build_dir):
    subprocess.run([os.path.join(ROOT, "environment", "collect_env.sh"), outdir, build_dir],
                   capture_output=True, text=True, env=run_env())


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
    """Commit e estado registrados no build (generated/git_info.hpp, cmake/write_git_info.cmake)."""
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


if __name__ == "__main__":
    # Uso por scripts de shell (environment/isolated_session.sh): a mesma escolha de CPUs do runner.
    #   common.py resolve-cpus PLATAFORMA.json   -> CPUs de medição (ex.: 4,5), vazio se a plataforma não fixar
    #   common.py complement LISTA                -> CPUs online fora da LISTA (ex.: 0-3)
    import sys

    def _fmt(cpus):
        return ",".join(str(c) for c in sorted(cpus))

    if len(sys.argv) == 3 and sys.argv[1] == "resolve-cpus":
        plat = load_json(sys.argv[2])
        print(_fmt(resolve_cpus(plat.get("cpu_affinity"), str(plat.get("device", 0))) or []))
    elif len(sys.argv) == 3 and sys.argv[1] == "complement":
        with open("/sys/devices/system/cpu/online") as f:
            online = _cpu_list(f.read())
        print(_fmt(online - _cpu_list(sys.argv[2])))
    else:
        sys.exit("uso: common.py resolve-cpus PLATAFORMA.json | complement LISTA")
