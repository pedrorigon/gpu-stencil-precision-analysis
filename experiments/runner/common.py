"""Funções compartilhadas pelos scripts da Fase 1 (controle e coleta).

Somente biblioteca padrão (Python >= 3.8), para rodar em nós de cluster sem dependências extras.
Nenhuma característica de GPU é suposta: dispositivo, UUID e processos concorrentes são consultados.
"""
import copy
import csv
import datetime
import hashlib
import json
import math
import os
import platform as _platform
import re
import socket
import struct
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
STRATEGY_REGISTRY = os.path.join(ROOT, "experiments", "strategies.json")


def strategy_registry():
    """Active experiment catalog; the historical lists remain available for old campaigns."""
    with open(STRATEGY_REGISTRY) as stream:
        data = json.load(stream)["applications"]
    for app, rows in data.items():
        if {r["id"] for r in rows} != set(ALL_PRECISIONS[app]):
            raise ValueError("strategy registry differs from implemented IDs: " + app)
    return data


def active_precisions(application):
    return tuple(r["id"] for r in strategy_registry()[application] if r["active"])


def strategy_info(application, precision):
    registry = strategy_registry()[application]
    row = next((r for r in registry if r["id"] == precision), None)
    if row is not None:
        return row
    import strategy_registry as V2
    strategy, binary = V2.resolve(application, precision)
    default = next(r for r in registry if r["id"] == strategy["default_implementation"])
    return dict(default, id=binary["id"], minimum_compute_capability=binary["minimum_compute_capability"])


UNIFIED_SCHEMAS = ("unified_stencil_experiment/1", "unified_stencil_experiment/2")  # v2: DEC-041


def design_runner(design):
    """Executor de um desenho (DEC-039): um desenho unificado (DEC-038; "schema" no .meta.json ao lado do CSV) só roda
    em run_experiment.py, que aplica a semente de arredondamento de cada réplica e as fases de evidência; os demais, em
    run_campaign.py. Caminho relativo à raiz do repositório."""
    sidecar = os.path.splitext(design)[0] + ".meta.json"
    schema = load_json(sidecar).get("schema") if os.path.exists(sidecar) else None
    if schema == "stencil_investigation/1":  # investigação dirigida (DEC-041): run_investigation.py
        return os.path.join("experiments", "runner", "run_investigation.py")
    return os.path.join("experiments", "runner", "run_experiment.py" if schema in UNIFIED_SCHEMAS else "run_campaign.py")
# Bytes por elemento do estado gravado (armazenamento), para estimar disco.
STATE_BYTES = {"fp64": 8, "fp32": 4, "fp8e4m3s": 1, "fp8e5m2s": 1}
# Saídas das campanhas e da análise: não contam para o estado "limpo" da árvore (DEC-026).
OUTPUT_PATHS = ("data", "results")
# Layout dos dados (DEC-041, decisão do usuário): results/raw/<id>/ guarda os dados brutos de cada execução, imutáveis depois
# que ela termina; results/processed/<id>/, o que a análise produz a partir deles. <id> = <commit7>-<experimento>-<nó>-<UTC>
# (raw_id). data/ e as campanhas antigas ficam como estão.
RAW_ROOT = os.path.join(ROOT, "results", "raw")
PROCESSED_ROOT = os.path.join(ROOT, "results", "processed")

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


def utc_stamp():
    """Instante em UTC no formato compacto dos identificadores (20261110T150203Z): ordem alfabética = cronológica."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def short_commit(root=None):
    p = subprocess.run(["git", "-C", root or ROOT, "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 and p.stdout.strip() else "nogit"


def raw_id(experiment, node=None, commit=None, stamp=None):
    """Identificador de uma pasta de dados brutos ou processados: <commit7>-<experimento>-<nó>-<UTC> (DEC-041). O nó
    entra porque o mesmo commit e o mesmo experimento rodam em paralelo em nós diferentes."""
    name = re.sub(r"[^A-Za-z0-9.]+", "-", str(experiment)).strip("-") or "experiment"
    return f"{commit or short_commit()}-{name}-{node or node_name()}-{stamp or utc_stamp()}"


def find_raw(root, commit, experiment, node):
    """A pasta mais recente de root com o mesmo commit, experimento e nó (retomada), ou None."""
    name = re.sub(r"[^A-Za-z0-9.]+", "-", str(experiment)).strip("-")
    prefix = f"{commit}-{name}-{node}-"
    if not os.path.isdir(root):
        return None
    found = sorted(d for d in os.listdir(root) if d.startswith(prefix) and re.fullmatch(r"\d{8}T\d{6}Z", d[len(prefix):])
                   and os.path.isdir(os.path.join(root, d)))
    return found[-1] if found else None


def design_meta(design):
    """Metadados do desenho (o .meta.json ao lado do CSV), ou {} se não houver."""
    path = os.path.splitext(design)[0] + ".meta.json"
    return load_json(path) if os.path.exists(path) else {}


def design_experiment(design):
    """Nome do experimento de um desenho: o declarado nos metadados (desenho v2) ou o nome do arquivo."""
    return design_meta(design).get("experiment") or os.path.splitext(os.path.basename(design))[0]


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
    """Grava num temporário, força o disco e só então troca: uma queda no meio deixa o arquivo anterior inteiro."""
    path = os.fspath(path)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def repair_csv_tail(path, log=print):
    """Uma queda no meio de um acréscimo pode deixar a última linha pela metade. Na retomada, o trecho sem fim de linha
    sai do arquivo e fica guardado ao lado (<arquivo>.truncated-<UTC>), para auditoria; nada é descartado em silêncio.
    Devolve se havia trecho truncado."""
    if not os.path.exists(path):
        return False
    with open(path, "rb") as f:
        data = f.read()
    if not data or data.endswith(b"\n"):
        return False
    cut = data.rfind(b"\n") + 1
    keep = path + ".truncated-" + utcnow().replace(":", "").replace("-", "")
    with open(keep, "wb") as f:
        f.write(data[cut:])
        f.flush()
        os.fsync(f.fileno())
    with open(path, "r+b") as f:
        f.truncate(cut)
        f.flush()
        os.fsync(f.fileno())
    log(f"linha incompleta no fim de {path} guardada em {keep}")
    return True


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


# Cache da trava calibrada (DEC-041, DIFF-43): a trava estável de um nó para uma configuração, para não recalibrar a cada
# campanha no mesmo nó. A chave identifica tudo o que muda a potência dos kernels: nó, GPU (UUID, modelo, driver), limite
# de potência, código dos kernels (árvore src/ do commit), imagem do contêiner, catálogo de estratégias, as cargas em que a
# trava foi calibrada e a receita da calibração. Um acerto ainda passa pela verificação curta sob carga; se ela falhar, a
# sessão recalibra. As cargas entram na chave (DIFF-48) porque a calibração usa as do desenho em execução: sem elas, a
# trava de um smoke, calibrada em malhas de 24³ com pouca potência, seria reaproveitada pela campanha completa no mesmo nó.
LOCK_CACHE_DIR = "~/stencil-locks"
CALIBRATION_RECIPE = ("calibração v2 (DIFF-43, DIFF-48): varredura sem trava de todas as estratégias ativas nas cargas de "
                      "calibração do desenho (calibration_workloads, gravadas na chave) com regiões de 2 s; trava = maior clock "
                      "aceito abaixo do menor sustentado menos 30 MHz; verificação com aquecimento de 30 s e regiões de 5 s dos "
                      "pares que limitaram ou passaram de 90% do limite, e dos kernels Tensor Core e DP4A; até quatro degraus "
                      "de 15 MHz abaixo")
# Cargas padrão da calibração: uma por aplicação, a de maior potência conhecida. HotSpot3D 1024x1024x32, em que a L40S e a
# RTX 4090 limitaram por potência; Fletcher c120 (no c376, os kernels Tensor Core ficaram em 200 a 240 W, longe do limite, e
# os inteiros levam minutos por simulação).
CALIBRATION_WORKLOADS = ["hs3d-1024x1024x32-s5000", "fl-tti-c120-a16-t0.5"]


def calibration_workloads(defaults, design_wids, catalog):
    """As cargas da calibração e da verificação que fazem parte do desenho em execução (os exemplos que serão medidos). Para
    uma aplicação sem nenhuma delas no desenho, a maior carga dela no desenho, em células; sem desenho, as padrão. No
    desenho completo, as padrão estão nele; num desenho de teste (smoke), são as malhas dele."""
    if not design_wids:
        return list(defaults)
    out = []
    for app in ("hotspot3d", "fletcher"):
        mine = [w for w in defaults if catalog[w]["application"] == app and w in design_wids]
        if not mine:
            own = [w for w in sorted(design_wids) if w in catalog and catalog[w]["application"] == app]
            if own:
                mine = [max(own, key=lambda w: int(catalog[w]["nx"]) * int(catalog[w]["ny"]) * int(catalog[w]["nz"]))]
        out += mine
    return out


def design_calibration_workloads(design=None):
    """As cargas de calibração do desenho em DESIGN (CSV), ou as padrão sem desenho."""
    design_wids = {r["workload_id"] for r in read_csv(design)} if design else set()
    return calibration_workloads(CALIBRATION_WORKLOADS, design_wids, load_workloads(workload_catalogs()))


def lock_cache_fields(node, device=0, root=None, image_id=None, workloads=None):
    """Campos da chave do cache da trava, lidos do nó (nvidia-smi), do repositório e do ambiente; workloads são as cargas
    em que a trava é calibrada (design_calibration_workloads)."""
    out, _ = nvidia_smi(["-i", str(device), "--query-gpu=uuid,name,driver_version,power.limit", "--format=csv,noheader,nounits"])
    uuid = name = driver = limit = None
    if out:
        uuid, name, driver, limit = [x.strip() for x in out.strip().splitlines()[0].split(",")]
    tree = subprocess.run(["git", "-C", root or ROOT, "rev-parse", "HEAD:src"], capture_output=True, text=True)
    return {"node": node, "gpu_uuid": uuid, "gpu_model": name, "driver": driver, "power_limit_w": limit,
            "src_tree": tree.stdout.strip() if tree.returncode == 0 else None,
            "image_id": image_id if image_id is not None else (os.environ.get("STENCIL_IMAGE_ID") or None),
            "registry_sha256": sha256(STRATEGY_REGISTRY), "recipe": CALIBRATION_RECIPE,
            "calibration_workloads": sorted(workloads) if workloads else None}


def lock_cache_key(fields):
    required = ("node", "gpu_uuid", "driver", "power_limit_w", "src_tree", "calibration_workloads")
    if any(fields.get(k) in (None, "", []) for k in required):
        return None  # sem a identidade completa, não há cache: calibra
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()[:16]


def lock_cache_path(fields, key, cache_dir=None):
    """Arquivo do cache: em cache_dir, em STENCIL_LOCK_CACHE (por exemplo, o disco do nó num teste) ou em ~/stencil-locks."""
    root = cache_dir or os.environ.get("STENCIL_LOCK_CACHE") or LOCK_CACHE_DIR
    return os.path.join(os.path.expanduser(root), f"{fields['node']}-{key}.json")


def lock_cache_get(fields, cache_dir=None):
    key = lock_cache_key(fields)
    if not key:
        return None
    path = lock_cache_path(fields, key, cache_dir)
    if not os.path.exists(path):
        return None
    entry = load_json(path)
    return entry if entry.get("key") == key and entry.get("fields") == fields else None


def lock_cache_put(fields, lock_mhz, memory_mhz, probe_csv, session, cache_dir=None):
    key = lock_cache_key(fields)
    if not key:
        return None
    path = lock_cache_path(fields, key, cache_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pairs = os.path.splitext(path)[0] + ".probe.csv"
    if probe_csv and os.path.exists(probe_csv):
        with open(probe_csv, "rb") as src, open(pairs, "wb") as dst:
            dst.write(src.read())
    write_json(path, {"key": key, "fields": fields, "lock_mhz": int(lock_mhz),
                      "memory_clock_mhz": int(memory_mhz) if str(memory_mhz).strip().isdigit() else None,
                      "probe_csv": pairs if os.path.exists(pairs) else None, "session": session,
                      "calibrated_utc": utcnow()})
    return path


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


def background_cpus(measured, allowed=None, perf=None, core_of=None):
    """CPUs das tarefas de fundo de uma sessão (cópias e situação; DEC-033), longe das CPUs medidas: num processador
    híbrido, os núcleos de eficiência; senão, as CPUs fora dos núcleos físicos das CPUs medidas (o que exclui também
    os irmãos de SMT delas). Vazio se não sobrar nenhuma. allowed, perf e core_of substituem a topologia do nó (testes).
    """
    allowed = set(os.sched_getaffinity(0) if allowed is None else allowed)
    perf = set(performance_cpus() if perf is None else perf)
    core_of = core_of or _core_of
    pool = (allowed - perf) if perf and (allowed - perf) else allowed
    busy = {core_of(c) for c in (measured or [])}
    return sorted(c for c in pool if core_of(c) not in busy)


def node_name():
    """Nome curto do nó, como `hostname -s`."""
    return socket.gethostname().split(".")[0]


def site_value(plat, key, node=None, arch=None, gpu=None):
    """Valor de site.<key> da plataforma (factorial.sbatch; DEC-033). Um escalar vale em qualquer nó; um mapa é
    resolvido pelo nome do nó, depois pelo modelo da GPU (nome do nvidia-smi, ex. "NVIDIA GeForce RTX 4090"), pela
    arquitetura (`uname -m`) e por fim por "default". None se ausente."""
    value = (plat.get("site") or {}).get(key)
    if not isinstance(value, dict):
        return value
    for k in (node or node_name(), gpu, arch or _platform.machine(), "default"):
        if k and k in value:
            return value[k]
    return None


def lock_plan(plat, node=None, arch=None, gpu=None, override=None):
    """(trava em MHz ou None, modo) da GPU deste nó (DEC-033). Trava comum para hardware comum: site.gpu_lock_mhz por
    modelo de GPU. Modos: "fixed" aplica a trava direto (já sustentada neste nó, em site.gpu_lock_verified, ou dada
    pelo usuário em STENCIL_CLOCK_MHZ); "verify" aplica a trava comum do modelo e a verifica sob carga antes de medir;
    "probe" (modelo sem trava, ou STENCIL_CLOCK_MHZ=0) deixa a sonda escolher o maior clock aceito e estável na GPU."""
    if override not in (None, ""):
        return (None, "probe") if str(override).strip() == "0" else (int(override), "fixed")
    lock = site_value(plat, "gpu_lock_mhz", node, arch, gpu)
    if lock in (None, "", 0, "0"):
        return None, "probe"
    return int(lock), ("fixed" if site_value(plat, "gpu_lock_verified", node, arch, gpu) is True else "verify")


# Sessão do PCAD (environment/pcad_session.sh): opções de controls.apply que ela repassa ao aplicar os controles de
# CPU (as de GPU ficam com a própria sessão, que verifica a trava sob carga) e os controles que ela sempre exige.
SESSION_APPLY_OPTIONS = ("--cpu-freq", "--numa-balancing")
SESSION_EXPECT = {"cpu.governor": "performance", "cpu.boost": "0", "gpu.graphics_procs": "0"}


def session_apply_options(base):
    """(repassadas, ignoradas): opções de controls.apply da plataforma base, aos pares opção/valor."""
    apply = [str(a) for a in ((base.get("controls") or {}).get("apply") or [])]
    used, ignored = [], []
    i = 0
    while i < len(apply):
        value = apply[i + 1] if i + 1 < len(apply) and not apply[i + 1].startswith("--") else None
        pair = apply[i:i + 2] if value is not None else apply[i:i + 1]
        (used if apply[i] in SESSION_APPLY_OPTIONS and value is not None else ignored).extend(pair)
        i += len(pair)
    return used, ignored


def session_platform(base, cpus="", lock="", status=None):
    """Plataforma de uma sessão do PCAD: exige os controles que a sessão aplica (CPU em performance sem boost, nenhum
    processo gráfico na GPU e, se controls.apply da base pedir, o balanceamento de NUMA), fixa as CPUs de medição e a
    trava observada. Um controle que não existe no nó nem tem equivalente (valor "na" em status) deixa de ser exigido
    e fica documentado em unsupported_not_required (controls.unsupported = "record", o padrão; decisão do usuário,
    DEC-033); com "block", ele é exigido assim mesmo. Um controle que existe e não ficou no valor pedido é sempre
    exigido."""
    p = copy.deepcopy(base)
    p["_doc_session"] = "Gerada por environment/pcad_session.sh: controles aplicados pela sessão e exigidos aqui."
    c = p.setdefault("controls", {})
    expect = dict(SESSION_EXPECT)
    used, _ = session_apply_options(base)
    if "--numa-balancing" in used:
        expect["kernel.numa_balancing"] = used[used.index("--numa-balancing") + 1]
    if c.get("unsupported", "record") == "record" and status is not None:
        missing = [k for k in expect if status.get(k) == "na"]
        # Sem o governor performance, a frequência fixa (mín. = máx. na base, aplicada pela sessão) é o equivalente.
        governors = status.get("cpu.governors_available") or ""
        if "cpu.governor" in expect and "cpu.governor" not in missing and governors \
                and "performance" not in governors.split(","):
            missing.append("cpu.governor")
        for k in missing:
            del expect[k]
        if missing:
            c["unsupported_not_required"] = missing
    c.update(policy="require", apply=[], expect=expect)
    c["expect_sm_clock_mhz"] = int(lock) if lock else None
    if cpus:
        p["cpu_affinity"] = [int(x) for x in cpus.split(",")]
    p["require_clean_git"] = True
    return p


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
    """Catálogos de workloads padrão: experiments/workloads/<aplicação>/workloads.csv, as malhas cúbicas (DEC-028) e as
    cargas no formato de chip do Rodinia do desenho v2 (DEC-041)."""
    paths = [os.path.join(ROOT, "experiments", "workloads", app, name) for app in PRECISIONS
             for name in ("workloads.csv", "workloads_cubic.csv", "workloads_chip.csv", "workloads_smoke.csv")]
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
             # ID da imagem do contêiner (podman image inspect), passado pela sessão do PCAD (DEC-041, achado P2).
             "image_id": os.environ.get("STENCIL_IMAGE_ID") or None,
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
    # Uso por scripts de shell (isolated_session.sh, pcad_session.sh, factorial.sbatch): as mesmas escolhas do runner.
    #   common.py resolve-cpus PLATAFORMA.json             -> CPUs de medição (ex.: 4,5), vazio se a plataforma não fixar
    #   common.py complement LISTA                          -> CPUs online fora da LISTA (ex.: 0-3)
    #   common.py site PLATAFORMA.json CHAVE [--node N] [--arch A] [--gpu MODELO]
    #                                                       -> site.CHAVE resolvido para o nó, com variáveis e ~ expandidas
    #   common.py lock-plan PLATAFORMA.json [--node N] [--arch A] [--gpu MODELO]
    #                                                       -> "MODO [TRAVA]" (fixed, verify ou probe); lê STENCIL_CLOCK_MHZ
    #   common.py background-cpus PLATAFORMA.json          -> CPUs das tarefas de fundo (vazio se nenhuma)
    #   common.py session-apply PLATAFORMA.json            -> opções de controls.apply repassadas pela sessão, uma por linha
    #   common.py session-platform BASE.json SAÍDA.json CPUS TRAVA   -> plataforma da sessão do PCAD
    #   common.py check-controls PLATAFORMA.json           -> diferenças entre o estado e controls.expect; código 1 se
    #                                                         a política for require e houver alguma
    #   common.py design-runner DESENHO.csv                -> executor do desenho (run_experiment.py ou run_campaign.py)
    #   common.py design-experiment DESENHO.csv            -> nome do experimento (metadados do desenho ou nome do arquivo)
    #   common.py raw-id EXPERIMENTO [--node N] [--commit C] -> identificador novo <commit7>-<experimento>-<nó>-<UTC>
    #   common.py find-raw RAIZ COMMIT EXPERIMENTO NÓ      -> a pasta existente mais recente desse commit, experimento e nó
    #   common.py lock-get NÓ [--device D] [--cache DIR] [--design CSV]   -> "TRAVA MEMÓRIA CSV" do cache da trava, vazio
    #                                                         sem acerto; a chave inclui as cargas de calibração do desenho
    #   common.py lock-put NÓ TRAVA MEMÓRIA CSV SESSÃO [--device D] [--cache DIR] [--design CSV] -> grava a trava calibrada
    import argparse
    import sys

    def _fmt(cpus):
        return ",".join(str(c) for c in sorted(cpus))

    ap = argparse.ArgumentParser(prog="common.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("resolve-cpus").add_argument("platform")
    sub.add_parser("complement").add_argument("cpus")
    s = sub.add_parser("site")
    s.add_argument("platform")
    s.add_argument("key")
    for opt in ("--node", "--arch", "--gpu"):
        s.add_argument(opt)
    s = sub.add_parser("lock-plan")
    s.add_argument("platform")
    for opt in ("--node", "--arch", "--gpu"):
        s.add_argument(opt)
    sub.add_parser("background-cpus").add_argument("platform")
    sub.add_parser("session-apply").add_argument("platform")
    s = sub.add_parser("session-platform")
    for a in ("base", "out", "cpus", "lock"):
        s.add_argument(a)
    sub.add_parser("check-controls").add_argument("platform")
    sub.add_parser("design-runner").add_argument("design")
    sub.add_parser("design-experiment").add_argument("design")
    s = sub.add_parser("raw-id")
    s.add_argument("experiment")
    s.add_argument("--node")
    s.add_argument("--commit")
    s = sub.add_parser("find-raw")
    for name in ("root", "commit", "experiment", "node"):
        s.add_argument(name)
    s = sub.add_parser("lock-get")
    s.add_argument("node")
    s = sub.add_parser("lock-put")
    for name in ("node", "lock", "memory", "probe_csv", "session"):
        s.add_argument(name)
    for s in (sub.choices["lock-get"], sub.choices["lock-put"]):
        s.add_argument("--device", default="0")
        s.add_argument("--cache")
        s.add_argument("--design", help="desenho em execução: as cargas de calibração dele entram na chave (DIFF-48)")
    a = ap.parse_args()

    if a.cmd == "resolve-cpus":
        plat = load_json(a.platform)
        print(_fmt(resolve_cpus(plat.get("cpu_affinity"), str(plat.get("device", 0))) or []))
    elif a.cmd == "complement":
        with open("/sys/devices/system/cpu/online") as f:
            online = _cpu_list(f.read())
        print(_fmt(online - _cpu_list(a.cpus)))
    elif a.cmd == "site":
        v = site_value(load_json(a.platform), a.key, a.node, a.arch, a.gpu)
        print("" if v is None else os.path.expanduser(os.path.expandvars(str(v))))
    elif a.cmd == "lock-plan":
        lock, mode = lock_plan(load_json(a.platform), a.node, a.arch, a.gpu, os.environ.get("STENCIL_CLOCK_MHZ"))
        print(mode if lock is None else f"{mode} {lock}")
    elif a.cmd == "background-cpus":
        plat = load_json(a.platform)
        print(_fmt(background_cpus(resolve_cpus(plat.get("cpu_affinity"), str(plat.get("device", 0))))))
    elif a.cmd == "session-apply":
        used, ignored = session_apply_options(load_json(a.platform))
        if ignored:
            print(f"controls.apply: ignorado pela sessão (a GPU é controlada por ela): {' '.join(ignored)}", file=sys.stderr)
        if used:  # nenhuma linha (nem vazia) sem opções: a sessão repassa cada linha como argumento
            print("\n".join(used))
    elif a.cmd == "session-platform":
        base = load_json(a.base)
        record = (base.get("controls") or {}).get("unsupported", "record") == "record"
        p = session_platform(base, a.cpus, a.lock, controls_status(base.get("device", 0)) if record else None)
        with open(a.out, "w") as f:
            json.dump(p, f, indent=2, ensure_ascii=False)
    elif a.cmd == "check-controls":
        plat = load_json(a.platform)
        c = plat.get("controls") or {}
        mismatches = check_controls(controls_status(plat.get("device", 0)), c.get("expect") or {})
        for m in mismatches:
            print(f"{m['key']} = {m['actual']!r}, esperado {m['expected']!r}")
        sys.exit(1 if mismatches and c.get("policy") == "require" else 0)
    elif a.cmd == "design-runner":
        print(design_runner(a.design))
    elif a.cmd == "design-experiment":
        print(design_experiment(a.design))
    elif a.cmd == "raw-id":
        print(raw_id(a.experiment, a.node, a.commit))
    elif a.cmd == "find-raw":
        print(find_raw(a.root, a.commit, a.experiment, a.node) or "")
    elif a.cmd == "lock-get":
        fields = lock_cache_fields(a.node, a.device, workloads=design_calibration_workloads(a.design))
        entry = lock_cache_get(fields, a.cache)
        if entry:
            print(f"{entry['lock_mhz']} {entry.get('memory_clock_mhz') or '-'} {entry.get('probe_csv') or 'none'}")
    elif a.cmd == "lock-put":
        fields = lock_cache_fields(a.node, a.device, workloads=design_calibration_workloads(a.design))
        path = lock_cache_put(fields, a.lock, a.memory, a.probe_csv, a.session, a.cache)
        print(path or "")
