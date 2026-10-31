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
PRECISIONS = ("fp32", "fp64")
DTYPE = {"fp32": "f32", "fp64": "f64"}

# Ambiente fixado para os processos medidos: formato numérico independente de locale, índices CUDA na
# mesma ordem do nvidia-smi/NVML (barramento PCI) e módulos CUDA carregados na inicialização do contexto,
# fora da região medida (o carregamento sob demanda é o padrão desde o CUDA 12.2).
BASE_ENV = {"LC_ALL": "C", "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_MODULE_LOADING": "EAGER"}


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


def resolve_cpus(spec, device_index):
    """CPUs em que os processos medidos são fixados (sched_setaffinity), sem privilégios.

    spec: None/"none" (sem fixação), lista explícita, ou "auto": duas CPUs com afinidade à GPU, em núcleos
    físicos distintos (o processo tem a thread principal e a do amostrador NVML), evitando a CPU 0, que
    concentra interrupções e tarefas do sistema.
    """
    if spec in (None, "", "none"):
        return None
    if isinstance(spec, list):
        return sorted(int(c) for c in spec)
    allowed = os.sched_getaffinity(0)
    candidates = sorted(((gpu_local_cpus(device_index) or allowed) & allowed) - {0}) or sorted(allowed)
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


def workload_args(w):
    """Argumentos de linha de comando do HotSpot3D para um workload do catálogo."""
    args = ["--nx", w["nx"], "--ny", w["ny"], "--nz", w["nz"], "--steps", w["steps"], "--input", w["input"]]
    if w["input"] == "synthetic":
        args += ["--seed", w["seed"]]
    elif w["input"] == "rodinia":
        args += ["--temp-file", os.path.join(ROOT, w["temp_file"]), "--power-file", os.path.join(ROOT, w["power_file"])]
    return [str(a) for a in args]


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


def compare_states(build_dir, ref, ref_dtype, cand, cand_dtype, out_json):
    p = subprocess.run([os.path.join(build_dir, "stencil_compare"), "--reference", ref, "--reference-dtype", ref_dtype,
                        "--candidate", cand, "--candidate-dtype", cand_dtype, "--output", out_json],
                       capture_output=True, text=True, env=run_env())
    if p.returncode != 0:
        return {"error": p.stderr.strip() or f"stencil_compare código {p.returncode}"}
    return load_json(out_json)


def collect_environment(outdir, build_dir):
    subprocess.run([os.path.join(ROOT, "environment", "collect_env.sh"), outdir, build_dir],
                   capture_output=True, text=True, env=run_env())


def git_state():
    def git(*a):
        p = subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else None
    status = git("status", "--porcelain", "--untracked-files=no")
    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(status) if status is not None else None}
