#!/usr/bin/env python3
"""Verificação prévia de um nó do PCAD para o experimento fatorial (DEC-033) — somente leitura, de 1 a 2 min.

Antes de qualquer alteração no nó, confere o que faria a sessão falhar ou mudar de condição no meio do caminho: o job,
as ferramentas, a GPU, a trava de clock (se o nó tiver uma verificada), os controles de CPU que a sessão vai exigir, a
imagem para a arquitetura do nó, o disco local, a pasta de cópias, as CPUs de fundo e o tempo restante do job. Cada item
sai como OK, INFO, AVISO ou BLOQUEIO; o código de saída é 1 se houver algum bloqueio. Um item que não puder ser
conferido vira AVISO, e a verificação segue.

No nó (por acesso direto, dentro do job; nada roda no frontend), da raiz do repositório:
  export SLURM_JOB_ID=<job>
  python3 experiments/runner/preflight.py [--set full|smoke|validation|acceptance] [--platform JSON] [--report ARQUIVO]
Sem --platform, a plataforma vem da partição, como em factorial.sbatch; os demais valores, das mesmas variáveis
STENCIL_* e de site.* da plataforma (common.py site). factorial.sbatch chama este script com os valores que ele mesmo
resolveu (--scratch, --lock, --work, --backup...) e para antes de alterar o nó se houver bloqueio.
"""
import argparse
import glob
import os
import platform as _platform
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

# Arquitetura da imagem OCI (podman image inspect) para cada `uname -m`.
ARCH_OCI = {"x86_64": "amd64", "aarch64": "arm64"}
# Plataforma do experimento fatorial por partição; as demais usam a da tupi (mesma regra de factorial.sbatch).
PLATFORMS = {"grace": "experiments/platforms/pcad-grace-factorial.json"}
DEFAULT_PLATFORM = "experiments/platforms/pcad-tupi-factorial.json"
DESIGNS = {"full": "experiments/design/precision_factorial.csv", "smoke": "experiments/design/precision_factorial_smoke.csv",
           "validation": "experiments/design/precision_factorial_validation.csv",  # validação das estratégias (DEC-045)
           "acceptance": "experiments/design/precision_factorial_acceptance.csv"}  # conferência das regras (DEC-046)
# O desenho v2 (DEC-041) ainda não tem duração medida. Piso histórico: as 21.120 execuções do desenho unificado anterior
# no ritmo do catálogo antigo no tupi5 (DEC-031: cerca de 3,4 s por execução) somavam cerca de 20 h; o v2 tem 15.360
# execuções, cada uma com pelo menos 2 s de região medida. Não é medição desta campanha.
FULL_PERF_HOURS = 20
TOOLS = ("git", "rsync", "taskset", "flock", "nice", "df", "gzip", "sha256sum", "squeue", "nvidia-smi", "podman",
         "gpu_control", "cpufreq-set")
CPU = "/sys/devices/system/cpu"


def run(cmd, timeout=60, env=None):
    """(código, saída e erro) de um comando; código None se ele não existir ou passar do tempo."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)


def run_commit(src, ref=None):
    """Commit completo de `ref` (padrão HEAD) no repositório, ou None."""
    code, out = run(["git", "-C", src, "rev-parse", "--verify", "--quiet", f"{ref or 'HEAD'}^{{commit}}"])
    return out.strip() if code == 0 and out.strip() else None


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def default_platform(partition):
    return PLATFORMS.get(partition or "", DEFAULT_PLATFORM)


def parse_time_left(text):
    """Segundos de `squeue -o %L` ("1-02:03:04", "2:03:04", "3:04", "45"); None se ilimitado ou inválido."""
    text = (text or "").strip()
    days = 0
    if "-" in text:
        d, text = text.split("-", 1)
        if not d.isdigit():
            return None
        days = int(d)
    parts = text.split(":")
    if not text or len(parts) > 3 or not all(p.isdigit() for p in parts):
        return None
    h, m, s = [0] * (3 - len(parts)) + [int(p) for p in parts]
    return ((days * 24 + h) * 60 + m) * 60 + s


def parse_supported_pairs(text):
    """Pares (memória, gráfico) de `nvidia-smi --query-supported-clocks=memory,graphics --format=csv,noheader,nounits`."""
    pairs = []
    for line in (text or "").splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) == 2 and f[0].isdigit() and f[1].isdigit():
            pairs.append((int(f[0]), int(f[1])))
    return pairs


def lock_supported(pairs, lock):
    """(aceito, maior clock gráfico): `lock` com a maior memória, a usada sob carga quando só o gráfico é travado —
    o mesmo critério de supported_clock em environment/hpc_controls.sh."""
    top = max(m for m, _ in pairs)
    graphics = sorted(g for m, g in pairs if m == top)
    return lock in graphics, (graphics[-1] if graphics else None)


def driver_major(version):
    try:
        return int(str(version).split(".")[0])
    except ValueError:
        return None


class Report:
    def __init__(self):
        self.lines, self.blocks = [], 0

    def add(self, level, item, text):
        line = f"{level:<9}{item}: {text}"
        self.lines.append(line)
        print(line, flush=True)
        self.blocks += level == "BLOQUEIO"


def check_job(r, node):
    job = os.environ.get("SLURM_JOB_ID")
    if not job:
        r.add("BLOQUEIO", "job", "SLURM_JOB_ID não definida: export SLURM_JOB_ID=<job que mantém este nó> "
                                 "(gpu_control só funciona dentro dele)")
        return {}
    code, out = run(["squeue", "-h", "-j", job, "-t", "R", "-o", "%N|%P|%L|%e"])
    line = out.strip().splitlines()[0] if code == 0 and out.strip() else ""
    if not line:
        r.add("BLOQUEIO", "job", f"o job {job} não está rodando (squeue: {out.strip()[:160] or 'sem saída'})")
        return {}
    nodes, partition, left, end = (line.split("|") + [""] * 4)[:4]
    code, names = run(["scontrol", "show", "hostnames", nodes])
    hosts = names.split() if code == 0 else [nodes]
    if node not in hosts:
        r.add("BLOQUEIO", "job", f"o job {job} roda em {nodes}, não em {node}")
    else:
        r.add("OK", "job", f"{job} rodando em {nodes} (partição {partition}); termina em {end}, restam {left}")
    return {"job": job, "partition": partition, "left_s": parse_time_left(left), "end": end}


def check_host(r, node, arch):
    code, out = run(["lscpu"])
    model = next((ln.split(":", 1)[1].strip() for ln in out.splitlines() if ln.startswith("Model name:")), None) \
        if code == 0 else None
    r.add("INFO", "nó", f"{node}, {arch}, kernel {_platform.release()}, CPU {model or 'não informada'}, "
                        f"CPUs online {read(CPU + '/online') or '?'}")


def check_tools(r):
    missing = [t for t in TOOLS if shutil.which(t) is None]
    if missing:
        r.add("BLOQUEIO", "ferramentas", "ausentes: " + ", ".join(missing))
    else:
        r.add("OK", "ferramentas", ", ".join(TOOLS))


def check_gpu(r, device):
    code, out = run(["nvidia-smi", "-i", str(device), "--query-gpu=name,driver_version,compute_cap,memory.total",
                     "--format=csv,noheader"])
    if code != 0:
        r.add("BLOQUEIO", "GPU", f"nvidia-smi falhou: {out.strip()[:200]}")
        return
    r.add("INFO", "GPU", out.strip())
    major = driver_major(out.split(",")[1].strip() if "," in out else "")
    if major is not None and major < 530:
        r.add("AVISO", "GPU", f"driver {major} < 530: o gpu_control usa a interface antiga (-ac) e não trava só o clock "
                              "gráfico; a sonda tenta o par memória/gráfico")
    code, apps = run(["nvidia-smi", "--query-compute-apps=pid,process_name", "--format=csv,noheader"])
    if code == 0 and apps.strip():
        r.add("BLOQUEIO", "GPU", f"outros processos de computação: {apps.strip()[:200]}")


LOCK_MODES = {"fixed": "aplicada direto (já sustentada neste nó, ou dada em STENCIL_CLOCK_MHZ)",
              "verify": "comum ao modelo de GPU: verificada sob carga nesta placa antes de medir (alguns minutos); "
                        "se não se sustentar, a sessão para sem medir"}


def gpu_model(device):
    code, out = run(["nvidia-smi", "-i", str(device), "--query-gpu=name", "--format=csv,noheader"])
    return out.strip().splitlines()[0].strip() if code == 0 and out.strip() else ""


def check_lock(r, device, lock, mode, gpu):
    if mode == "probe" or not lock or lock == "0":
        r.add("INFO", "trava de clock", f"sem trava para {gpu or 'esta GPU'}: a sonda escolhe o maior clock aceito e "
                                        "estável nesta GPU e o verifica sob carga")
        return
    try:
        mhz = int(lock)
    except ValueError:
        r.add("BLOQUEIO", "trava de clock", f"valor inválido: {lock!r}")
        return
    code, out = run(["nvidia-smi", "-i", str(device), "--query-supported-clocks=memory,graphics",
                     "--format=csv,noheader,nounits"])
    pairs = parse_supported_pairs(out) if code == 0 else []
    how = LOCK_MODES.get(mode, mode)
    if not pairs:
        r.add("AVISO", "trava de clock", f"{mhz} MHz, {how}; não conferida contra a lista de clocks aceitos "
                                         "(indisponível; hpc_controls.sh confere de novo ao aplicar)")
        return
    ok, top = lock_supported(pairs, mhz)
    if ok:
        r.add("OK", "trava de clock", f"{mhz} MHz entre os clocks aceitos (até {top} MHz), {how}")
    else:
        r.add("BLOQUEIO", "trava de clock", f"{mhz} MHz fora dos clocks aceitos por esta GPU (até {top} MHz): outro "
                                            "hardware; STENCIL_CLOCK_MHZ=0 roda a sonda, ou corrija site.gpu_lock_mhz")


def nominal_khz(policy):
    """Frequência nominal ACPI CPPC da primeira CPU da política, em kHz (o equivalente da base no ARM), ou None."""
    first = (read(policy + "/affected_cpus") or "0").split()[0]
    mhz = read(f"{CPU}/cpu{first}/acpi_cppc/nominal_freq") or ""
    return int(mhz) * 1000 if mhz.isdigit() and int(mhz) > 0 else None


def base_source(policy):
    """De onde hpc_controls.sh tira a frequência base desta política (a mesma ordem de target_khz) e se é a base."""
    if os.path.exists(policy + "/base_frequency"):
        return "base_frequency (intel_pstate)", True
    if os.path.exists(policy + "/scaling_available_frequencies"):
        return "maior de scaling_available_frequencies (acpi-cpufreq; com o boost desligado, a base)", True
    nominal = nominal_khz(policy)
    if nominal:
        return f"nominal ACPI CPPC, {nominal // 1000} MHz (equivalente da base no ARM)", True
    return "cpuinfo_max_freq: o nó não publica a base, e a frequência fica fixa no máximo (como no exemplo do PCAD)", False


def check_cpu_controls(r, plat):
    """Os controles de CPU e de kernel que a sessão aplica e exige (seção 6 da página do PCAD), pelo mesmo comando ou
    pelo equivalente nesta arquitetura. O que o nó não tem, nem equivalente, fica documentado e não é exigido
    (controls.unsupported = "record", o padrão; DEC-033); um controle que existe e não pode ser aplicado bloqueia."""
    absent = "BLOQUEIO" if (plat.get("controls") or {}).get("unsupported", "record") == "block" else "AVISO"
    note = " (documentado, não exigido)" if absent == "AVISO" else " (controls.unsupported = block)"
    policies = sorted(glob.glob(CPU + "/cpufreq/policy*"))
    check_governor(r, policies, absent, note)
    check_boost(r, policies, absent, note)
    used, ignored = C.session_apply_options(plat)
    if "--numa-balancing" in used:
        check_numa(r, absent, note)
    if ignored:
        r.add("AVISO", "controls.apply", "opções ignoradas pela sessão, que controla a GPU por conta própria: "
                                         + " ".join(ignored))


def check_governor(r, policies, absent, note):
    if not policies:
        r.add(absent, "CPU", f"sem cpufreq neste nó: governor e frequência não controláveis{note}")
        return
    driver = read(CPU + "/cpu0/cpufreq/scaling_driver") or "na"
    governors = (read(policies[0] + "/scaling_available_governors") or "").split()
    if governors and "performance" not in governors:
        r.add("AVISO", "CPU", f"driver {driver}: governor performance ausente ({' '.join(governors)}); a frequência "
                              f"fixa (mín. = máx.) é o equivalente{note}")
    else:
        r.add("OK", "CPU", f"driver {driver}, {len(policies)} políticas, governor performance disponível")
    source, is_base = base_source(policies[0])
    r.add("OK" if is_base else "AVISO", "frequência base", source)


def check_boost(r, policies, absent, note):
    boost = next((f for f in (CPU + "/cpufreq/boost", CPU + "/intel_pstate/no_turbo") if os.path.exists(f)), None)
    nominal = nominal_khz(policies[0]) if policies else None
    if boost is None and nominal:
        r.add("OK", "boost", f"sem arquivo de boost; equivalente: frequência máxima limitada à nominal ({nominal // 1000} MHz)")
    elif boost is None:
        r.add(absent, "boost", f"sem arquivo de boost e sem frequência nominal publicada{note}")
    elif not os.access(boost, os.W_OK):
        r.add("BLOQUEIO", "boost", f"{boost} existe, mas sem permissão de escrita")
    else:
        r.add("OK", "boost", f"{boost} gravável (valor atual {read(boost)})")


def check_numa(r, absent, note):
    if not os.path.exists("/proc/sys/kernel/numa_balancing"):
        r.add(absent, "NUMA", f"kernel.numa_balancing não existe neste kernel{note}")
        return
    code, out = run(["sudo", "-n", "-l", "/sbin/sysctl", "kernel.numa_balancing=0"])
    if code == 0:
        r.add("OK", "NUMA", f"sudo -n /sbin/sysctl permitido (valor atual {read('/proc/sys/kernel/numa_balancing')})")
    else:
        r.add("BLOQUEIO", "NUMA", f"kernel.numa_balancing existe, mas sudo -n /sbin/sysctl não é permitido: "
                                  f"{out.strip()[:160]}")


def check_image(r, container, archive, arch):
    if not container.startswith("podman:"):
        r.add("BLOQUEIO", "imagem", f"o contêiner tem de ser podman:<imagem>; é {container!r}")
        return
    image = container[len("podman:"):]
    code, out = run(["podman", "info", "--format", "{{.Host.Arch}}"])
    if code != 0:
        r.add("BLOQUEIO", "podman", f"podman info falhou (XDG_RUNTIME_DIR={os.environ.get('XDG_RUNTIME_DIR', '')}): "
                                    f"{out.strip()[:160]}")
        return
    want = ARCH_OCI.get(arch, arch)
    code, _ = run(["podman", "image", "exists", image])
    if code != 0:
        if archive and os.path.isfile(archive):
            r.add("OK", "imagem", f"{image} será carregada de {archive}; a sessão confere a arquitetura depois da carga")
        else:
            how = ("construa com environment/build_image.sh neste nó (environment/README.md §4.6)" if arch != "x86_64"
                   else "copie o arquivo para ~/gpu-stencil-images/ (environment/README.md §4.5)")
            r.add("BLOQUEIO", "imagem", f"{image} ausente neste nó e nenhum arquivo para {arch} "
                                        f"({archive or 'site.image_archive sem valor para este nó'}): {how}")
        return
    code, got = run(["podman", "image", "inspect", "--format", "{{.Architecture}}", image])
    got = got.strip() if code == 0 else ""
    if got and got != want:
        r.add("BLOQUEIO", "imagem", f"{image} é {got}, e este nó é {arch} ({want}): carregue a imagem desta arquitetura")
        return
    code, out = run(["podman", "run", "--rm", "--device", "nvidia.com/gpu=all", image, "nvidia-smi", "-L"], timeout=180)
    if code != 0:
        r.add("BLOQUEIO", "imagem", f"GPU inacessível no contêiner (CDI, --device nvidia.com/gpu=all): {out.strip()[-200:]}")
    else:
        r.add("OK", "imagem", f"{image} ({got or 'arquitetura não informada'}), GPU visível no contêiner")


def nearest_existing(path):
    while path and not os.path.exists(path):
        path = os.path.dirname(path.rstrip("/")) or "/"
    return path or "/"


def check_disk(r, scratch, min_free):
    if not scratch:
        r.add("BLOQUEIO", "disco", "site.scratch sem valor para este nó")
        return
    base = nearest_existing(scratch)
    if not os.access(base, os.W_OK):
        r.add("BLOQUEIO", "disco", f"{scratch}: sem permissão de escrita em {base}")
        return
    st = os.statvfs(base)
    free = st.f_bavail * st.f_frsize / 2 ** 30
    where = scratch + ("" if base == scratch else f" (a criar, em {base})")
    if free < min_free:
        r.add("BLOQUEIO", "disco", f"{where}: {free:.0f} GiB livres; o mínimo é {min_free:.0f} GiB")
    else:
        r.add("OK", "disco", f"{where}: {free:.0f} GiB livres (mínimo {min_free:.0f})")


def check_backup(r, backup, node, set_name):
    base = nearest_existing(backup)
    if not os.access(base, os.W_OK):
        r.add("BLOQUEIO", "cópias", f"{backup}: sem permissão de escrita em {base}")
        return
    # A cópia final é um arquivo único (raw.tar; DEC-039): a de outro nó na mesma pasta seria substituída.
    mark, owner = os.path.join(backup, "COPIA_FINAL.txt"), ""
    if os.path.isfile(mark):
        with open(mark, errors="replace") as f:
            text = f.read()
        if ", nó " in text:
            owner = text.split(", nó ", 1)[1].split(",", 1)[0].strip()
    if owner and owner != node:
        r.add("BLOQUEIO", "cópias", f"{backup} já tem a cópia final do nó {owner} (COPIA_FINAL.txt), que a deste nó "
                                    "substituiria: use a pasta por nó (padrão)")
        return
    raw = os.path.join(backup, "raw")  # cópias arquivo por arquivo, anteriores ao DEC-039
    others = sorted(d for d in (os.listdir(raw) if os.path.isdir(raw) else [])
                    if d.startswith(f"factorial_{set_name}_") and d != f"factorial_{set_name}_{node}")
    if others:
        r.add("AVISO", "cópias", f"{backup} já tem campanhas de outros nós ({', '.join(others)}): a acurácia dos dois "
                                 "nós se mistura nessa pasta; prefira a pasta por nó (padrão)")
    else:
        r.add("OK", "cópias", backup)


def check_cpus(r, plat, background):
    measured = C.resolve_cpus(plat.get("cpu_affinity"), str(plat.get("device", 0)))
    r.add("INFO", "CPUs de medição", ",".join(map(str, measured)) if measured else "sem fixação")
    cpus = ",".join(map(str, C.background_cpus(measured))) if background == "auto" else background
    if not cpus:
        r.add("AVISO", "CPUs de fundo", "nenhuma disponível: cópias e situação rodam sem fixação (nice 19)")
        return
    code, _ = run(["taskset", "-c", cpus, "true"])
    if code != 0:
        r.add("AVISO", "CPUs de fundo", f"{cpus} inválidas neste nó: cópias e situação rodam sem fixação (nice 19)")
        return
    shared = sorted({C._core_of(c) for c in C._cpu_list(cpus)} & {C._core_of(c) for c in (measured or [])})
    if shared:
        r.add("AVISO", "CPUs de fundo", f"{cpus} dividem núcleos físicos com as CPUs de medição")
    else:
        r.add("OK", "CPUs de fundo", cpus + (" (auto)" if background == "auto" else ""))


def check_repo(r, src, design):
    code, head = run(["git", "-C", src, "rev-parse", "HEAD"])
    if code != 0:
        r.add("BLOQUEIO", "repositório", f"{src} não é um repositório Git")
        return None
    head = head.strip()
    path = os.path.join(src, design)
    if not os.path.isfile(path):
        r.add("BLOQUEIO", "repositório", f"desenho inexistente: {design}")
        return head
    workloads = C.load_workloads(C.workload_catalogs())
    ids = {row["workload_id"] for row in C.read_csv(path)}
    unknown = sorted(ids - set(workloads))
    inputs = [f for w in sorted(ids & set(workloads)) if workloads[w].get("input") == "rodinia"
              for f in (workloads[w]["temp_file"], workloads[w]["power_file"])]
    missing = sorted({f for f in inputs if not os.path.isfile(os.path.join(src, f))})
    if unknown:
        r.add("BLOQUEIO", "repositório", f"workloads do desenho fora dos catálogos: {', '.join(unknown)}")
    if missing:
        r.add("BLOQUEIO", "repositório", "dados do Rodinia ausentes (fora do Git; environment/README.md §4.5): "
                                         + ", ".join(missing))
    if not unknown and not missing:
        r.add("OK", "repositório", f"commit {head[:7]}; desenho {design} e suas entradas presentes")
    return head


def check_work(r, work, commit, head):
    """Commit desta execução (o atual, a versão mais recente, ou o de STENCIL_COMMIT) e a cópia de trabalho dele: cada
    commit tem a sua, então uma execução nova nunca reaproveita a de outra versão do código (DEC-033)."""
    note = "" if commit == head else f" (STENCIL_COMMIT; o atual é {head[:7]})"
    if not os.path.isdir(os.path.join(work, ".git")):
        r.add("INFO", "commit", f"{commit[:7]}{note}: execução nova, em {work}")
        return
    code, out = run(["git", "-C", work, "rev-parse", "HEAD"])
    have = out.strip() if code == 0 else "?"
    if have != commit:
        r.add("BLOQUEIO", "commit", f"{work} está no commit {have[:7]}, e esta execução é do {commit[:7]}: use outro "
                                    "STENCIL_WORK")
    else:
        r.add("INFO", "commit", f"{commit[:7]}{note}: retomada da execução em {work}")


def check_upstream(r, src):
    """A cópia do repositório tem a versão mais recente? Compara o commit atual com a ponta do ramo no remoto (git
    ls-remote, só leitura; no PCAD, o remoto é o repositório no home, environment/README.md §4.5)."""
    code, branch = run(["git", "-C", src, "symbolic-ref", "--quiet", "--short", "HEAD"])
    if code != 0:
        r.add("INFO", "versão", "HEAD destacado: sem ramo para comparar com o remoto")
        return
    branch = branch.strip()
    code, remote = run(["git", "-C", src, "config", f"branch.{branch}.remote"])
    remote = remote.strip() if code == 0 and remote.strip() else "origin"
    code, merge = run(["git", "-C", src, "config", f"branch.{branch}.merge"])  # o ramo de origem configurado
    ref = merge.strip() if code == 0 and merge.strip() else f"refs/heads/{branch}"
    upstream = f"{remote}/{ref.replace('refs/heads/', '', 1)}"
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=5"}
    code, out = run(["git", "-C", src, "ls-remote", remote, ref], timeout=30, env=env)
    tip = out.split()[0] if code == 0 and out.strip() else None
    head = run_commit(src) or ""
    if tip is None:
        r.add("AVISO", "versão", f"não conferida contra {upstream} ({out.strip()[:120] or 'ramo ausente no remoto'})")
    elif tip == head:
        r.add("OK", "versão", f"{branch} em dia com {upstream} ({head[:7]})")
    elif run(["git", "-C", src, "merge-base", "--is-ancestor", tip, head])[0] == 0:
        r.add("INFO", "versão", f"{branch} à frente de {upstream} ({head[:7]})")
    else:
        r.add("AVISO", "versão", f"{upstream} tem uma versão mais nova ({tip[:7]}) que esta cópia ({head[:7]}): "
                                 f"git -C {src} pull --ff-only antes de rodar, para usar o código mais recente")


def check_runs(r, root, commit):
    """Execuções deste conjunto já na área de cópias, por commit e nó. O nó é fator da análise: compare nós que
    rodaram o mesmo commit."""
    runs = {}
    for c in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        nodes = sorted(n for n in os.listdir(os.path.join(root, c)) if os.path.isdir(os.path.join(root, c, n))) \
            if len(c) == 7 and all(ch in "0123456789abcdef" for ch in c) and os.path.isdir(os.path.join(root, c)) else []
        if nodes:
            runs[c] = nodes
    if not runs:
        r.add("INFO", "execuções", f"nenhuma ainda em {root}")
        return
    listed = "; ".join(f"{c} ({', '.join(n)})" for c, n in runs.items())
    other = any(c != commit[:7] for c in runs)
    r.add("INFO", "execuções", f"já registradas, por commit: {listed}"
                               + (f". Esta é do {commit[:7]}: para comparar nós, o mesmo commit em todos" if other else ""))


def check_time(r, job, set_name):
    left = job.get("left_s")
    if left is None:
        r.add("INFO", "tempo", "tempo restante do job desconhecido")
    elif set_name == "full":
        note = (f"a duração do conjunto full unificado (DEC-038) ainda não foi medida; só as execuções de desempenho, no ritmo "
                f"do catálogo antigo, levariam cerca de {FULL_PERF_HOURS} h, sem validação, perfis e controles. A campanha para "
                "antes do fim (arquivo de parada) e continua noutro job neste mesmo nó")
        r.add("AVISO" if left < FULL_PERF_HOURS * 3600 else "INFO", "tempo", f"restam {left / 3600:.1f} h; {note}")
    else:
        r.add("OK", "tempo", f"restam {left / 3600:.1f} h")


def check_network(r):
    code, out = run(["curl", "-sS", "-m", "8", "-o", "/dev/null", "-w", "%{http_code}",
                     "https://cache.nixos.org/nix-cache-info"], timeout=15)
    r.add("INFO", "internet", f"sim (HTTP {out.strip()})" if code == 0 else "sem acesso (só importa para construir a imagem)")


def guarded(r, item, fn, *args):
    try:
        return fn(r, *args)
    except Exception as e:  # noqa: BLE001 — um item com erro não pode derrubar a verificação inteira
        r.add("AVISO", item, f"não conferido ({type(e).__name__}: {e})")
        return None


def resolve_values(a, plat, node, arch, gpu="", env=None, home=None, commit=""):
    """Valores do nó na ordem de factorial.sbatch: argumento explícito; senão a variável STENCIL_* (só onde o
    factorial.sbatch a aceita); senão site.* da plataforma para este nó; senão o padrão do factorial.sbatch, que separa
    cópia de trabalho e pasta de cópias por commit (os 7 primeiros caracteres) e por nó."""
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")

    def site(key):
        v = C.site_value(plat, key, node, arch, gpu)
        return "" if v is None else os.path.expanduser(os.path.expandvars(str(v)))

    def pick(arg, var, fallback):
        if arg is not None:
            return arg
        return (var and env.get(var)) or fallback()

    if a.lock is not None:  # já resolvida por factorial.sbatch (common.py lock-plan)
        lock, mode = a.lock, a.lock_mode or ("probe" if a.lock in ("", "0") else "fixed")
    else:
        mhz, mode = C.lock_plan(plat, node, arch, gpu, env.get("STENCIL_CLOCK_MHZ"))
        lock = "" if mhz is None else str(mhz)
    v = {"scratch": pick(a.scratch, None, lambda: site("scratch")),
         "container": pick(a.container, "STENCIL_CONTAINER", lambda: site("container")),
         "archive": pick(a.archive, "STENCIL_IMAGE_ARCHIVE", lambda: site("image_archive")),
         "lock": lock, "lock_mode": mode,
         "background": pick(a.background, None, lambda: site("background_cpus")),
         "min_free": a.min_free_gib if a.min_free_gib is not None else float(site("min_free_gib") or 150)}
    c7 = (commit or "")[:7]
    v["runs_root"] = os.path.join(home, f"stencil-factorial-{a.set}")
    v["work"] = pick(a.work, "STENCIL_WORK",
                     lambda: os.path.join(v["scratch"], f"stencil-factorial-{a.set}" + (f"-{c7}" if c7 else "")))
    v["backup"] = pick(a.backup, "STENCIL_BACKUP", lambda: os.path.join(v["runs_root"], c7, node))
    return v


def run_checks(r, a, plat, node, arch, job):
    device = plat.get("device", 0)
    gpu = a.gpu_model if a.gpu_model is not None else gpu_model(device)
    head = run_commit(a.src) or ""
    commit = a.commit or run_commit(a.src, os.environ.get("STENCIL_COMMIT")) or head
    v = resolve_values(a, plat, node, arch, gpu, commit=commit)
    guarded(r, "nó", check_host, node, arch)
    guarded(r, "ferramentas", check_tools)
    guarded(r, "GPU", check_gpu, device)
    guarded(r, "trava de clock", check_lock, device, v["lock"], v["lock_mode"], gpu)
    guarded(r, "CPU", check_cpu_controls, plat)
    guarded(r, "imagem", check_image, v["container"], v["archive"], arch)
    guarded(r, "disco", check_disk, v["scratch"], v["min_free"])
    guarded(r, "cópias", check_backup, v["backup"], node, a.set)
    guarded(r, "CPUs", check_cpus, plat, v["background"])
    if guarded(r, "repositório", check_repo, a.src, DESIGNS[a.set]) and commit:
        guarded(r, "commit", check_work, v["work"], commit, head)
        guarded(r, "execuções", check_runs, v["runs_root"], commit)
    guarded(r, "tempo", check_time, job, a.set)
    if not a.no_network:
        guarded(r, "versão", check_upstream, a.src)
        if shutil.which("curl"):
            guarded(r, "internet", check_network)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=C.ROOT, help="raiz do repositório (padrão: a deste script)")
    ap.add_argument("--platform", help="plataforma, relativa a --src (padrão: STENCIL_PLATFORM ou a da partição)")
    ap.add_argument("--set", choices=sorted(DESIGNS), default=os.environ.get("STENCIL_SET") or "full")
    ap.add_argument("--node", help="nome curto do nó (padrão: hostname -s)")
    ap.add_argument("--gpu-model", help="nome da GPU (padrão: o do nvidia-smi)")
    ap.add_argument("--commit", help="commit desta execução (padrão: STENCIL_COMMIT ou o atual do repositório)")
    for k in ("scratch", "container", "archive", "lock", "lock-mode", "background", "work", "backup"):
        ap.add_argument(f"--{k}", help="valor já resolvido por factorial.sbatch")
    ap.add_argument("--min-free-gib", type=float)
    ap.add_argument("--report", help="grava também o relatório neste arquivo")
    ap.add_argument("--no-network", action="store_true",
                    help="não consulta o remoto do repositório (versão mais recente) nem o acesso à internet")
    a = ap.parse_args(argv)

    node, arch = a.node or C.node_name(), _platform.machine()
    r = Report()
    print(f"verificação prévia em {node} ({arch}), {time.strftime('%F %T %Z')}, conjunto {a.set}", flush=True)
    try:
        job = guarded(r, "job", check_job, node) or {}
        partition = os.environ.get("SLURM_JOB_PARTITION") or job.get("partition") or ""
        plat_rel = a.platform or os.environ.get("STENCIL_PLATFORM") or default_platform(partition)
        try:
            plat = C.load_json(os.path.join(a.src, plat_rel))
        except (OSError, ValueError) as e:
            r.add("BLOQUEIO", "plataforma", f"{plat_rel}: {e}")
            return 1
        r.add("INFO", "plataforma", plat_rel)
        run_checks(r, a, plat, node, arch, job)
        verdict = f"{r.blocks} bloqueio(s): nada foi alterado" if r.blocks else "sem bloqueios"
        print(f"resultado: {verdict}", flush=True)
        r.lines.append(f"resultado: {verdict}")
        return 1 if r.blocks else 0
    finally:
        if a.report:
            try:
                os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
                with open(a.report, "w") as f:
                    f.write(f"verificação prévia em {node} ({arch}), {time.strftime('%F %T %Z')}, conjunto {a.set}\n")
                    f.write("\n".join(r.lines) + "\n")
            except OSError as e:
                print(f"relatório não gravado em {a.report}: {e}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
