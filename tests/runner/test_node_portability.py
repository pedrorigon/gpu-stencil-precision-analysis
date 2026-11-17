#!/usr/bin/env python3
"""Testes da portabilidade do experimento fatorial entre nós do PCAD (DEC-033), sem GPU dedicada nem Slurm.

  python3 -m pytest tests/runner -q        (ou: python3 tests/runner/test_node_portability.py)

Conferem: a resolução de site.* por nó, modelo de GPU e arquitetura (a tupi5 resolve os mesmos valores de antes); o
plano de trava (comum ao mesmo modelo de GPU, verificada nas placas ainda não verificadas; sonda para outro hardware);
as CPUs de fundo em três topologias; a plataforma da sessão, igual byte a byte à do código anterior para a tupi5; os
controles ausentes, documentados e não exigidos, e os equivalentes do ARM (nominal ACPI CPPC) numa árvore sysfs falsa; a
parada pelo relógio do job, com um squeue falso; a verificação prévia; o executor de cada desenho (DEC-039); e a parte
de factorial.sbatch que roda antes de alterar o nó (STENCIL_DRY_RUN), com o nome do nó e o modelo da GPU falsos. Só leem
o estado desta máquina (nvidia-smi, sysfs); nada é alterado nela.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from reprohpc import __file__ as reprohpc_file

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUNNER = os.path.join(ROOT, "experiments", "runner")
sys.path.insert(0, RUNNER)
import common as C  # noqa: E402
import preflight as P  # noqa: E402

TUPI = os.path.join(ROOT, "experiments", "platforms", "pcad-tupi-factorial.json")
GRACE = os.path.join(ROOT, "experiments", "platforms", "pcad-grace-factorial.json")
FACTORIAL = os.path.join(ROOT, "experiments", "runner", "slurm", "factorial.sbatch")
WATCHER = os.path.join(ROOT, "experiments", "runner", "slurm", "stop_at_deadline.sh")
HPC = os.path.join(ROOT, "environment", "hpc_controls.sh")
RTX4090, L40S = "NVIDIA GeForce RTX 4090", "NVIDIA L40S"
# site.* da plataforma da tupi antes do DEC-033 (escalares): os valores da tupi5 nos testes de 09/11 (DEC-031).
TUPI5_BEFORE = {"scratch": "/scratch/$USER", "container": "podman:gpu-stencil-env:nixpkgs-6f06d20",
                "image_archive": "~/gpu-stencil-images/gpu-stencil-env-nixpkgs-6f06d20.tar.gz",
                "gpu_lock_mhz": None, "background_cpus": "16-31", "min_free_gib": 150}
# DEC-041 (DIFF-43): nenhuma trava fixa na plataforma; o primeiro job de cada campanha a calibra. A lógica da trava comum
# ao modelo (DEC-033) continua valendo para uma trava dada na plataforma: os testes dela usam SHARED_LOCK.
SHARED_LOCK = {"gpu_lock_mhz": {"tupi5": 2535, RTX4090: 2535, "default": None}, "gpu_lock_verified": {"tupi5": True}}


def shared_lock(path):
    plat = C.load_json(path)
    return dict(plat, site=dict(plat["site"], **SHARED_LOCK))
# Estado dos controles como no tupi5 depois do apply da sessão (session_tupi5_20261108T150323Z, controls_after).
TUPI5_STATUS = {"cpu.governor": "performance", "cpu.boost": "0", "gpu.graphics_procs": "0", "kernel.numa_balancing": "0",
                "cpu.governors_available": "conservative,ondemand,userspace,powersave,performance,schedutil"}


def old_session_platform(base, cpus, lock):
    """make_platform de environment/pcad_session.sh antes do DEC-033, como estava no heredoc."""
    p = copy.deepcopy(base)
    p["_doc_session"] = "Gerada por environment/pcad_session.sh: controles aplicados pela sessão e exigidos aqui."
    c = p.setdefault("controls", {})
    c.update(policy="require", apply=[], expect={"cpu.governor": "performance", "cpu.boost": "0", "gpu.graphics_procs": "0"})
    c["expect_sm_clock_mhz"] = int(lock) if lock else None
    if cpus:
        p["cpu_affinity"] = [int(x) for x in cpus.split(",")]
    p["require_clean_git"] = True
    return p


def dumps(p):
    return json.dumps(p, indent=2, ensure_ascii=False)  # o formato com que a sessão grava platform.json


def common_cli(*args, env=None):
    return subprocess.run([sys.executable, os.path.join(RUNNER, "common.py"), *args],
                          capture_output=True, text=True, env=env)


def clean_env(home, **extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SLURM_", "STENCIL_"))}
    runtime = str(Path(reprohpc_file).parents[1])
    paths = os.pathsep.join(filter(None, (runtime, env.get("PYTHONPATH"))))
    return {**env, "HOME": home, "PYTHONPATH": paths, **extra}


def created(home):
    """Pastas do experimento criadas em `home` (cópias, imagens); as de configuração de ferramentas não contam."""
    return sorted(n for n in os.listdir(home) if n.startswith(("stencil-", "gpu-stencil")))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text + "\n")


def fake_cpu_tree(root, driver="cppc_cpufreq", nominal_mhz="3100", max_khz="3400000", boost=None,
                  governors="performance schedutil", available_khz=None):
    """Árvore /sys/devices/system/cpu mínima, de uma política com duas CPUs (como o hpc_controls.sh a lê)."""
    pol = os.path.join(root, "cpufreq", "policy0")
    for name, value in (("scaling_governor", "schedutil"), ("scaling_min_freq", "1000000"), ("scaling_max_freq", max_khz),
                        ("cpuinfo_min_freq", "1000000"), ("cpuinfo_max_freq", "3400000"), ("scaling_cur_freq", "2000000"),
                        ("affected_cpus", "0 1"), ("scaling_available_governors", governors)):
        write(os.path.join(pol, name), value)
    if available_khz:
        write(os.path.join(pol, "scaling_available_frequencies"), available_khz)
    write(os.path.join(root, "cpu0", "cpufreq", "scaling_driver"), driver)
    write(os.path.join(root, "online"), "0-1")
    if nominal_mhz:
        write(os.path.join(root, "cpu0", "acpi_cppc", "nominal_freq"), nominal_mhz)
    if boost is not None:
        write(os.path.join(root, "cpufreq", "boost"), boost)
    return pol


class SiteValue(unittest.TestCase):
    def test_scalar_is_the_same_on_every_node(self):
        plat = {"site": {"min_free_gib": 150}}
        for node, arch in (("tupi5", "x86_64"), ("grace1", "aarch64")):
            self.assertEqual(C.site_value(plat, "min_free_gib", node, arch), 150)

    def test_map_order_is_node_gpu_arch_default(self):
        plat = {"site": {"k": {"tupi5": "nó", RTX4090: "gpu", "aarch64": "arq", "default": "padrão"},
                         "sem": {"tupi5": 1}}}
        self.assertEqual(C.site_value(plat, "k", "tupi5", "x86_64", RTX4090), "nó")
        self.assertEqual(C.site_value(plat, "k", "tupi1", "x86_64", RTX4090), "gpu")
        self.assertEqual(C.site_value(plat, "k", "grace1", "aarch64", L40S), "arq")
        self.assertEqual(C.site_value(plat, "k", "tupi1", "x86_64", ""), "padrão")
        self.assertIsNone(C.site_value(plat, "sem", "tupi1", "x86_64"))
        self.assertIsNone(C.site_value(plat, "ausente", "tupi5", "x86_64"))

    def test_tupi5_resolves_the_values_it_used_before(self):
        plat = C.load_json(TUPI)
        for gpu in (RTX4090, "", "GPU não identificada"):
            for key, before in TUPI5_BEFORE.items():
                self.assertEqual(C.site_value(plat, key, "tupi5", "x86_64", gpu), before, (key, gpu))

    def test_grace_platform(self):
        plat = C.load_json(GRACE)
        self.assertEqual(C.site_value(plat, "image_archive", "grace1", "aarch64", L40S),
                         "~/gpu-stencil-images/gpu-stencil-env-nixpkgs-6f06d20-aarch64.tar.gz")
        # DEC-041 (DIFF-43): a trava é calibrada no primeiro job de cada campanha, como nos outros modelos.
        self.assertIsNone(C.site_value(plat, "gpu_lock_mhz", "grace1", "aarch64", L40S))
        self.assertEqual(C.site_value(plat, "background_cpus", "grace1", "aarch64", L40S), "auto")
        # Na grace1, o trabalho fica no NVMe /ssd; o disco do sistema (/scratch) estava quase cheio (DEC-039).
        self.assertEqual(C.site_value(plat, "scratch", "grace1", "aarch64", L40S), "/ssd/$USER")
        self.assertEqual(C.site_value(plat, "scratch", "grace2", "aarch64", L40S), "/scratch/$USER")
        tupi = C.load_json(TUPI)
        for k in ("warmup_ms", "warmup_runs", "nvml_interval_ms", "host_memory", "cpu_affinity", "sleep_between_runs_s",
                  "run_timeout_s", "max_attempts", "max_consecutive_failures", "require_clean_git"):
            self.assertEqual(plat[k], tupi[k], f"{k}: as condições de medição têm de ser as mesmas em todos os nós")

    def test_cli_expands_variables_and_home(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.json")
            with open(path, "w") as f:
                json.dump({"site": {"a": "/scratch/$USER", "b": {"tupi5": "~/x", RTX4090: "y", "default": None}}}, f)
            env = {**os.environ, "HOME": "/casa/teste", "USER": "fulano"}
            self.assertEqual(common_cli("site", path, "a", env=env).stdout, "/scratch/fulano\n")
            self.assertEqual(common_cli("site", path, "b", "--node", "tupi5", env=env).stdout, "/casa/teste/x\n")
            self.assertEqual(common_cli("site", path, "b", "--node", "tupi1", "--gpu", RTX4090, env=env).stdout, "y\n")
            self.assertEqual(common_cli("site", path, "b", "--node", "tupi1", env=env).stdout, "\n")


class LockPlan(unittest.TestCase):
    """Trava comum ao mesmo hardware (modelo de GPU); outro hardware, a sonda (decisão do usuário, DEC-033)."""

    def test_same_gpu_model_shares_the_lock(self):
        tupi = shared_lock(TUPI)
        self.assertEqual(C.lock_plan(tupi, "tupi5", "x86_64", RTX4090), (2535, "fixed"))
        self.assertEqual(C.lock_plan(tupi, "tupi5", "x86_64", ""), (2535, "fixed"))  # consulta do modelo falhou
        for node in ("tupi1", "tupi3", "tupi6"):
            self.assertEqual(C.lock_plan(tupi, node, "x86_64", RTX4090), (2535, "verify"), node)

    def test_other_hardware_is_probed(self):
        self.assertEqual(C.lock_plan(shared_lock(TUPI), "tupi1", "x86_64", "NVIDIA GeForce RTX 3070"), (None, "probe"))

    def test_every_model_calibrates_its_lock(self):
        # DIFF-43: sem trava fixa nas plataformas, o primeiro job de cada campanha calibra (modo probe da sessão).
        for path, node, arch, gpu in ((TUPI, "tupi5", "x86_64", RTX4090), (TUPI, "tupi1", "x86_64", RTX4090),
                                      (GRACE, "grace1", "aarch64", L40S)):
            self.assertEqual(C.lock_plan(C.load_json(path), node, arch, gpu), (None, "probe"), node)

    def test_user_override(self):
        tupi = shared_lock(TUPI)
        self.assertEqual(C.lock_plan(tupi, "tupi5", "x86_64", RTX4090, "0"), (None, "probe"))
        self.assertEqual(C.lock_plan(tupi, "tupi1", "x86_64", RTX4090, "2400"), (2400, "fixed"))
        self.assertEqual(C.lock_plan(tupi, "tupi1", "x86_64", RTX4090, ""), (2535, "verify"))

    def test_cli(self):
        env = {k: v for k, v in os.environ.items() if k != "STENCIL_CLOCK_MHZ"}
        with tempfile.TemporaryDirectory() as d:
            shared = os.path.join(d, "tupi.json")
            with open(shared, "w") as f:
                json.dump(shared_lock(TUPI), f)
            self.assertEqual(common_cli("lock-plan", shared, "--node", "tupi5", env=env).stdout, "fixed 2535\n")
            self.assertEqual(common_cli("lock-plan", shared, "--node", "tupi1", "--gpu", RTX4090, env=env).stdout,
                             "verify 2535\n")
        self.assertEqual(common_cli("lock-plan", TUPI, "--node", "tupi5", env=env).stdout, "probe\n")
        self.assertEqual(common_cli("lock-plan", GRACE, "--node", "grace1", "--gpu", L40S, env=env).stdout, "probe\n")
        bad = common_cli("lock-plan", TUPI, "--node", "tupi1", env={**env, "STENCIL_CLOCK_MHZ": "rápido"})
        self.assertNotEqual(bad.returncode, 0)  # factorial.sbatch para com "trava da GPU indefinida"


def git(*args, cwd):
    p = subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=cwd, capture_output=True, text=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                            "GIT_COMMITTER_EMAIL": "t@t"})
    if p.returncode != 0:
        raise RuntimeError(p.stderr)
    return p.stdout.strip()


class CodeVersion(unittest.TestCase):
    """Cada execução usa a versão mais recente do código; cada commit tem cópia de trabalho e cópias próprias, e a
    verificação prévia avisa se a cópia do repositório estiver atrás do remoto (decisão do usuário, DEC-033)."""

    def test_new_run_or_resume_of_the_same_commit(self):
        with tempfile.TemporaryDirectory() as d:
            work, head = os.path.join(d, "work"), "a" * 40
            r = P.Report()
            P.check_work(r, work, head, head)
            self.assertIn("aaaaaaa: execução nova", r.lines[-1])
            r = P.Report()
            P.check_work(r, work, "b" * 40, head)
            self.assertIn("STENCIL_COMMIT; o atual é aaaaaaa", r.lines[-1])

    def test_runs_listed_by_commit_and_node(self):
        with tempfile.TemporaryDirectory() as root:
            for c, n in (("16b2b4c", "tupi5"), ("16b2b4c", "tupi1"), ("abc1234", "grace1")):
                os.makedirs(os.path.join(root, c, n))
            os.makedirs(os.path.join(root, "raw"))  # pasta que não é de commit: ignorada
            r = P.Report()
            P.check_runs(r, root, "abc1234" + "0" * 33)
            self.assertIn("16b2b4c (tupi1, tupi5); abc1234 (grace1)", r.lines[-1])
            self.assertIn("o mesmo commit em todos", r.lines[-1])

    def test_warns_when_the_copy_is_behind_the_remote(self):
        with tempfile.TemporaryDirectory() as d:
            bare, copy_, other = (os.path.join(d, x) for x in ("remoto.git", "copia", "outra"))
            git("init", "-q", "--bare", "-b", "main", bare, cwd=d)
            git("clone", "-q", bare, copy_, cwd=d)
            git("commit", "-q", "--allow-empty", "-m", "a", cwd=copy_)
            git("push", "-q", "origin", "HEAD:main", cwd=copy_)
            git("branch", "-q", "--set-upstream-to=origin/main", cwd=copy_)
            r = P.Report()
            P.check_upstream(r, copy_)
            self.assertTrue(r.lines[-1].startswith("OK"), r.lines[-1])
            git("clone", "-q", bare, other, cwd=d)  # alguém (o Codex, outra máquina) envia uma versão nova
            git("commit", "-q", "--allow-empty", "-m", "b", cwd=other)
            git("push", "-q", "origin", "HEAD:main", cwd=other)
            r = P.Report()
            P.check_upstream(r, copy_)
            self.assertTrue(r.lines[-1].startswith("AVISO"), r.lines[-1])
            self.assertIn("pull --ff-only", r.lines[-1])
            git("pull", "-q", "--ff-only", cwd=copy_)
            r = P.Report()
            P.check_upstream(r, copy_)
            self.assertTrue(r.lines[-1].startswith("OK"), r.lines[-1])


class BackgroundCpus(unittest.TestCase):
    def test_hybrid_processor_uses_the_efficiency_cores(self):  # como o i9-14900KF da tupi5: E-cores 16-31
        core = lambda c: ("0", str(c // 2)) if c < 16 else ("0", str(100 + c))  # noqa: E731
        got = C.background_cpus([13, 15], allowed=range(32), perf=range(16), core_of=core)
        self.assertEqual(got, list(range(16, 32)))

    def test_smt_siblings_of_measured_cpus_are_avoided(self):  # como o Xeon da tupi1: irmãos c e c+8
        core = lambda c: ("0", str(c % 8))  # noqa: E731
        got = C.background_cpus([14, 15], allowed=range(16), perf=(), core_of=core)
        self.assertEqual(got, [0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13])

    def test_two_sockets_without_smt(self):  # como os dois Grace: 144 núcleos, sem SMT
        core = lambda c: (str(c // 72), str(c))  # noqa: E731
        got = C.background_cpus([70, 71], allowed=range(144), perf=(), core_of=core)
        self.assertEqual(len(got), 142)
        self.assertNotIn(70, got)
        self.assertNotIn(71, got)

    def test_without_measured_cpus_and_without_room(self):
        core = lambda c: ("0", str(c))  # noqa: E731
        self.assertEqual(C.background_cpus(None, allowed=range(4), perf=(), core_of=core), [0, 1, 2, 3])
        self.assertEqual(C.background_cpus([0, 1], allowed=range(2), perf=(), core_of=core), [])


class SessionPlatform(unittest.TestCase):
    def test_tupi5_session_platform_is_byte_identical_to_the_previous_code(self):
        base = C.load_json(TUPI)
        for status in (None, TUPI5_STATUS):
            for cpus, lock in (("13,15", "2535"), ("13,15", ""), ("", ""), ("4,5", "2760")):
                self.assertEqual(dumps(C.session_platform(base, cpus, lock, status)),
                                 dumps(old_session_platform(base, cpus, lock)), (status, cpus, lock))

    def test_grace_session_requires_numa_balancing_off(self):
        base = C.load_json(GRACE)
        self.assertEqual(C.session_apply_options(base), (["--numa-balancing", "0"], []))
        expect = C.session_platform(base, "70,71", "", {**TUPI5_STATUS})["controls"]["expect"]
        self.assertEqual(expect, {"cpu.governor": "performance", "cpu.boost": "0", "gpu.graphics_procs": "0",
                                  "kernel.numa_balancing": "0"})

    def test_absent_control_is_documented_not_required(self):
        status = {**TUPI5_STATUS, "cpu.boost": "na", "kernel.numa_balancing": "na"}
        c = C.session_platform(C.load_json(GRACE), "", "", status)["controls"]  # padrão: record
        self.assertNotIn("cpu.boost", c["expect"])
        self.assertNotIn("kernel.numa_balancing", c["expect"])
        self.assertEqual(c["unsupported_not_required"], ["cpu.boost", "kernel.numa_balancing"])
        self.assertEqual(c["policy"], "require")
        base = C.load_json(GRACE)
        base["controls"]["unsupported"] = "block"
        self.assertIn("cpu.boost", C.session_platform(base, "", "", status)["controls"]["expect"])

    def test_missing_performance_governor_is_documented(self):
        status = {**TUPI5_STATUS, "cpu.governor": "schedutil", "cpu.governors_available": "schedutil,powersave"}
        c = C.session_platform(C.load_json(GRACE), "", "", status)["controls"]
        self.assertNotIn("cpu.governor", c["expect"])
        self.assertEqual(c["unsupported_not_required"], ["cpu.governor"])

    def test_present_control_left_at_the_wrong_value_is_still_required(self):
        status = {**TUPI5_STATUS, "cpu.boost": "1"}
        self.assertEqual(C.session_platform(C.load_json(GRACE), "", "", status)["controls"]["expect"]["cpu.boost"], "0")

    def test_apply_options_passed_through_and_ignored(self):
        base = {"controls": {"apply": ["--cpu-freq", "2400000", "--gpu-clock-mhz", "2535", "--no-cpu",
                                       "--numa-balancing", "1"]}}
        self.assertEqual(C.session_apply_options(base),
                         (["--cpu-freq", "2400000", "--numa-balancing", "1"], ["--gpu-clock-mhz", "2535", "--no-cpu"]))

    def test_cli_session_apply_prints_no_line_without_options(self):
        # pcad_session.sh repassa cada linha como argumento: uma linha vazia viraria "opção desconhecida" no apply.
        p = common_cli("session-apply", TUPI)
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertEqual(common_cli("session-apply", GRACE).stdout, "--numa-balancing\n0\n")

    def test_cli_session_platform_on_this_machine(self):
        # O estado real desta máquina entra (record, o padrão); o resultado só pode diferir do código anterior pelos
        # controles que ela não tem, documentados.
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "platform.json")
            p = common_cli("session-platform", TUPI, out, "13,15", "2535")
            self.assertEqual(p.returncode, 0, p.stderr)
            got = C.load_json(out)
            old = old_session_platform(C.load_json(TUPI), "13,15", "2535")
            dropped = got["controls"].pop("unsupported_not_required", [])
            for k in dropped:
                old["controls"]["expect"].pop(k)
            self.assertEqual(got, old)


class CheckControlsCli(unittest.TestCase):
    def test_exit_code_follows_the_policy(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.json")
            for policy, code in (("require", 1), ("record", 0)):
                with open(path, "w") as f:
                    json.dump({"device": 0, "controls": {"policy": policy, "expect": {"cpu.governor": "inexistente"}}}, f)
                p = common_cli("check-controls", path)
                self.assertEqual(p.returncode, code, p.stdout + p.stderr)
                self.assertIn("cpu.governor", p.stdout)


class HpcControlsEquivalents(unittest.TestCase):
    """hpc_controls.sh numa árvore sysfs falsa (STENCIL_SYSFS_CPU): o equivalente do ARM (nominal ACPI CPPC) e o
    caminho de sempre do acpi-cpufreq (tupi5), sem nenhuma escrita (--dry-run)."""

    def hpc(self, root, *args):
        env = {**os.environ, "STENCIL_SYSFS_CPU": root}
        return subprocess.run(["bash", HPC, *args], capture_output=True, text=True, env=env, timeout=60)

    def status(self, root):
        return dict(ln.split("=", 1) for ln in self.hpc(root, "status").stdout.splitlines() if "=" in ln)

    def test_cppc_without_boost_file_uses_the_nominal_frequency(self):
        with tempfile.TemporaryDirectory() as root:
            pol = fake_cpu_tree(root)
            st = self.status(root)
            self.assertEqual(st["cpu.boost"], "1")  # máximo acima da nominal: pode passar da base
            self.assertEqual(st["cpu.boost_control"], "scaling_max_freq<=acpi_cppc/nominal_freq")
            self.assertEqual(st["cpu.governors_available"], "performance,schedutil")
            write(os.path.join(pol, "scaling_max_freq"), "3100000")
            self.assertEqual(self.status(root)["cpu.boost"], "0")  # limitada à nominal: o equivalente do boost desligado
            p = self.hpc(root, "apply", "--dry-run", "--backend", "sysfs", "--state", os.path.join(root, "s"),
                         "--cpu-freq", "base")
            self.assertIn(f"3100000 > {pol}/scaling_max_freq", p.stdout)
            self.assertIn("desligado pelo limite de frequência na nominal", p.stdout)
            self.assertNotIn("sem suporte", p.stderr)

    def test_without_nominal_and_without_boost_file_nothing_is_invented(self):
        with tempfile.TemporaryDirectory() as root:
            pol = fake_cpu_tree(root, nominal_mhz=None)
            self.assertEqual(self.status(root)["cpu.boost"], "na")
            p = self.hpc(root, "apply", "--dry-run", "--backend", "sysfs", "--state", os.path.join(root, "s"),
                         "--cpu-freq", "base")
            self.assertIn(f"3400000 > {pol}/scaling_max_freq", p.stdout)  # sem base publicada: o máximo
            self.assertIn("sem suporte: controle de boost não encontrado", p.stderr)

    def test_acpi_cpufreq_like_tupi5_is_unchanged(self):
        with tempfile.TemporaryDirectory() as root:
            pol = fake_cpu_tree(root, driver="acpi-cpufreq", boost="1", available_khz="3201000 3200000 800000")
            self.assertEqual(self.status(root)["cpu.boost"], "1")
            self.assertNotIn("cpu.boost_control", self.status(root))
            p = self.hpc(root, "apply", "--dry-run", "--backend", "sysfs", "--state", os.path.join(root, "s"),
                         "--cpu-freq", "base")
            self.assertIn(f"0 > {root}/cpufreq/boost", p.stdout)
            self.assertIn(f"3201000 > {pol}/scaling_max_freq", p.stdout)  # como no tupi5 (session.log de 08/11)


class StopAtDeadline(unittest.TestCase):
    def start(self, end_text, margin, stop_exists=False, stop_rel="STOP", blocker=None):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        with open(os.path.join(d, "fim"), "w") as f:
            f.write(end_text + "\n")
        fake = os.path.join(d, "squeue")
        with open(fake, "w") as f:
            f.write(f"#!/bin/sh\ncat '{d}/fim'\n")
        os.chmod(fake, 0o755)
        if blocker:  # um arquivo no lugar da pasta do arquivo de parada
            open(os.path.join(d, blocker), "w").close()
        self.stop = os.path.join(d, stop_rel)
        if stop_exists:
            open(self.stop, "w").close()
        env = {**os.environ, "PATH": d + os.pathsep + os.environ["PATH"]}
        return subprocess.Popen(["bash", WATCHER, "4242", self.stop, str(margin), "1"], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def tearDown(self):
        self.dir.cleanup()

    @staticmethod
    def end_in(seconds):
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + seconds))

    def test_asks_to_stop_when_the_margin_is_reached(self):
        p = self.start(self.end_in(4), margin=2)
        out, _ = p.communicate(timeout=15)
        self.assertEqual(p.returncode, 0)
        self.assertTrue(os.path.exists(self.stop))
        self.assertIn("parada pedida", out)

    def test_keeps_waiting_far_from_the_end_and_ignores_unparsable_output(self):
        for end in (self.end_in(3600), "Unknown", "", "N/A"):
            p = self.start(end, margin=1500)
            time.sleep(2.5)
            self.assertIsNone(p.poll(), f"terminou cedo com {end!r}")
            self.assertFalse(os.path.exists(self.stop), end)
            p.send_signal(signal.SIGTERM)
            p.communicate(timeout=10)
            self.assertEqual(p.returncode, 0)
            self.dir.cleanup()

    def test_existing_stop_file_is_left_alone(self):
        p = self.start(self.end_in(-10), margin=1500, stop_exists=True)
        out, _ = p.communicate(timeout=10)
        self.assertEqual((p.returncode, out), (0, ""))

    def test_creates_the_missing_folder_of_the_stop_file(self):
        # Validação na tupi1 (10/11): STOP=data/STOP, e uma cópia de trabalho nova não tem data/.
        p = self.start(self.end_in(4), margin=2, stop_rel=os.path.join("data", "STOP"))
        out, _ = p.communicate(timeout=15)
        self.assertEqual(p.returncode, 0)
        self.assertTrue(os.path.exists(self.stop))
        self.assertIn("parada pedida", out)

    def test_reports_once_and_keeps_trying_when_the_stop_file_cannot_be_created(self):
        p = self.start(self.end_in(-10), margin=1500, stop_rel=os.path.join("bloqueio", "STOP"), blocker="bloqueio")
        time.sleep(2.5)
        self.assertIsNone(p.poll(), "terminou calado, sem pedir a parada")
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(out.count("ERRO: arquivo de parada"), 1, out)


class StopFileFolder(unittest.TestCase):
    def test_the_work_copy_gets_the_stop_folder_before_anything_asks_to_stop(self):
        # Validação na tupi1 (10/11): sem tabela de custos, nada criava data/ na cópia de trabalho nova, e todo pedido de
        # parada falhava (executor, vigia do prazo e aviso TERM).
        with open(FACTORIAL, encoding="utf-8") as f:
            text = f.read()
        folder = text.index('mkdir -p "$(dirname "$STOP")" ||')
        self.assertLess(text.index('cd "$WORK" ||'), folder)
        for user in ('stop_at_deadline.sh" "$SLURM_JOB_ID"', "ask_stop() {", "--runner-arg --stop-file"):
            self.assertLess(folder, text.index(user), user)


COPY = os.path.join(ROOT, "experiments", "runner", "slurm", "copy_raw.sh")
LEFT = os.path.join(ROOT, "experiments", "runner", "slurm", "job_time_left.sh")


def fake_squeue(d, end_text):
    """PATH com um squeue falso que responde `end_text` como fim do job."""
    with open(os.path.join(d, "fim"), "w") as f:
        f.write(end_text + "\n")
    fake = os.path.join(d, "squeue")
    with open(fake, "w") as f:
        f.write(f"#!/bin/sh\ncat '{d}/fim'\n")
    os.chmod(fake, 0o755)
    return {**os.environ, "PATH": d + os.pathsep + os.environ["PATH"]}


class EndOfRunCopy(unittest.TestCase):
    """A cópia para o /home (copy_raw.sh), só no fim da execução: o job nunca termina com E/S em andamento, e a cópia é
    gravada de verdade (sync) num arquivo tar único, conferido pelo SHA-256 relido do destino (DEC-033, DEC-039)."""

    @staticmethod
    def sh(*args, env=None):
        return subprocess.run(["bash", *args], capture_output=True, text=True, env=env, timeout=120)

    @staticmethod
    def make_raw(root):
        write(os.path.join(root, "camp", "runs.csv"), "a,b")
        write(os.path.join(root, "camp", "runs", "r1", "final_state.bin"), "estado binário")
        write(os.path.join(root, "camp", "video.mp4"), "vídeo")
        write(os.path.join(root, "accuracy_evolution_a1", "fields", "s100.bin"), "amostra de campo")
        # Validação do executor unificado: as amostras ficam em fields/, e states é um link para elas (relocate_samples).
        write(os.path.join(root, "camp", "validation", "a1", "fields", "states", "s1.bin"), "amostra")
        os.symlink(os.path.join("fields", "states"), os.path.join(root, "camp", "validation", "a1", "states"))
        return root

    def test_job_time_left(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.sh(LEFT, "4242", env=fake_squeue(d, StopAtDeadline.end_in(600)))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(590 <= int(p.stdout) <= 600, p.stdout)
            self.assertLess(int(self.sh(LEFT, "4242", env=fake_squeue(d, StopAtDeadline.end_in(-60))).stdout), 0)
            for unknown in ("Unknown", "", "N/A"):
                self.assertEqual(self.sh(LEFT, "4242", env=fake_squeue(d, unknown)).returncode, 1, unknown)

    def test_final_copy_needs_time_left_in_the_job(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.sh(COPY, "can-copy", "4242", "300", env=fake_squeue(d, StopAtDeadline.end_in(60)))
            self.assertEqual(p.returncode, 1)
            self.assertIn("faltam só", p.stdout)
            for end in (StopAtDeadline.end_in(3600), "Unknown"):  # tempo de sobra, ou fim desconhecido
                p = self.sh(COPY, "can-copy", "4242", "300", env=fake_squeue(d, end))
                self.assertEqual((p.returncode, p.stdout), (0, ""), end)

    def test_final_copy_packs_text_and_field_samples_in_one_synced_checked_archive(self):
        import tarfile
        with tempfile.TemporaryDirectory() as d:
            src, archive = self.make_raw(os.path.join(d, "raw")), os.path.join(d, "copia", "raw.tar")
            mark = os.path.join(d, "copia", "COPIA_FINAL.txt")
            p = self.sh(COPY, "final", src, archive, mark, "job 4242, nó tupi5, commit abc", d)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("cópia final completa (raw.tar: 5 arquivos", p.stdout)
            with open(mark) as f:
                self.assertIn("job 4242, nó tupi5, commit abc: cópia final completa", f.read())
            with tarfile.open(archive) as t:
                members = {m.name: m for m in t.getmembers()}
            # Sem estados binários nem vídeos; as amostras de campo inteiras; o link states continua link; a lista dos
            # estados grandes que ficam no nó, vazia aqui.
            self.assertEqual(sorted(members), ["./LEFT_ON_NODE.sha256", "./accuracy_evolution_a1/fields/s100.bin",
                                               "./camp/runs.csv", "./camp/validation/a1/fields/states/s1.bin",
                                               "./camp/validation/a1/states"])
            self.assertTrue(members["./camp/validation/a1/states"].issym())
            self.assertEqual(members["./LEFT_ON_NODE.sha256"].size, 0)
            check = subprocess.run(["sha256sum", "-c", "raw.tar.sha256"], cwd=os.path.dirname(archive),
                                   capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            self.assertEqual(sorted(os.listdir(os.path.dirname(archive))),
                             ["COPIA_FINAL.txt", "LEFT_ON_NODE.sha256", "raw.tar", "raw.tar.sha256"])
            self.assertFalse(os.path.exists(os.path.join(d, ".raw.tar.local")), "o tar local tem de ser apagado")

    def test_no_periodic_copy_mode_is_left(self):
        p = self.sh(COPY, "periodic", "/a", "/b")  # a cópia durante a execução não existe mais (decisão do usuário)
        self.assertEqual(p.returncode, 2)

    def test_large_field_states_stay_on_the_node_listed_with_their_hashes(self):
        import tarfile
        with tempfile.TemporaryDirectory() as d:
            src, archive = self.make_raw(os.path.join(d, "raw")), os.path.join(d, "copia", "raw.tar")
            mark = os.path.join(d, "copia", "COPIA_FINAL.txt")
            big = os.path.join(src, "camp", "validation", "full_temperature_evolution", "a2", "fields", "fp32.bin")
            os.makedirs(os.path.dirname(big))
            with open(big, "wb") as f:
                f.write(os.urandom(2 * 1048576))  # acima do limite de 1 MiB deste teste
            env = {**os.environ, "STENCIL_COPY_MAX_FIELD_MIB": "1"}
            p = self.sh(COPY, "final", src, archive, mark, "job 1, nó tupi5, commit abc", env=env)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("no nó, fora da cópia: 1 estados de campo acima de 1 MiB", p.stdout)
            with tarfile.open(archive) as t:
                names = t.getnames()
                listed = t.extractfile("./LEFT_ON_NODE.sha256").read().decode()
            self.assertNotIn("./camp/validation/full_temperature_evolution/a2/fields/fp32.bin", names)
            self.assertIn("./camp/validation/a1/fields/states/s1.bin", names)  # as amostras pequenas continuam
            self.assertIn("./camp/validation/full_temperature_evolution/a2/fields/fp32.bin", listed)
            with open(os.path.join(os.path.dirname(archive), "LEFT_ON_NODE.sha256")) as f:
                self.assertEqual(f.read(), listed)
            check = subprocess.run(["sha256sum", "-c", "LEFT_ON_NODE.sha256"], cwd=src, capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)  # o que ficou no nó confere

    def test_a_copy_that_differs_from_the_source_keeps_the_previous_archive(self):
        with tempfile.TemporaryDirectory() as d:
            src, archive = self.make_raw(os.path.join(d, "raw")), os.path.join(d, "copia", "raw.tar")
            mark = os.path.join(d, "copia", "COPIA_FINAL.txt")
            self.assertEqual(self.sh(COPY, "final", src, archive, mark, "primeira").returncode, 0)
            with open(archive, "rb") as f:
                before = f.read()
            write(os.path.join(src, "camp", "runs.csv"), "a,b\n1,2")  # a campanha avançou desde a primeira cópia
            fake = os.path.join(d, "bin", "cp")  # uma cópia que chega corrompida ao destino
            write(fake, '#!/bin/sh\necho corrompido > "$2"')
            os.chmod(fake, 0o755)
            env = {**os.environ, "PATH": os.path.dirname(fake) + os.pathsep + os.environ["PATH"]}
            p = self.sh(COPY, "final", src, archive, mark, "corrompida", env=env)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("INCOMPLETA (o arquivo no destino difere da origem", p.stdout)
            with open(archive, "rb") as f:
                self.assertEqual(f.read(), before, "a cópia anterior tem de continuar intacta")
            self.assertFalse(os.path.exists(archive + ".new"))

    def test_final_copy_rejects_failed_data_or_marker_sync(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            src, dst = self.make_raw(os.path.join(d, "raw")), os.path.join(d, "copia", "raw.tar")
            mark = os.path.join(d, "copia", "COPIA_FINAL.txt")
            real_sync = shutil.which("sync")
            fake = os.path.join(d, "sync")
            env = {**os.environ, "PATH": d + os.pathsep + os.environ["PATH"]}
            with open(fake, "w") as f:
                f.write('#!/bin/sh\ncase "$2" in *COPIA_FINAL.txt) exec "' + real_sync + '" "$@";; *) exit 1;; esac\n')
            os.chmod(fake, 0o755)
            p = self.sh(COPY, "final", src, dst, mark, "sync dos dados", env=env)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("INCOMPLETA", p.stdout)
            with open(fake, "w") as f:
                f.write('#!/bin/sh\ncase "$2" in *COPIA_FINAL.txt) exit 1;; *) exec "' + real_sync + '" "$@";; esac\n')
            p = self.sh(COPY, "final", src, dst, mark, "sync da marca", env=env)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("NÃO CONFERIDA", p.stderr)

    def test_final_copy_reports_a_file_it_could_not_copy(self):
        if os.geteuid() == 0:
            self.skipTest("como root, a permissão não impede a leitura")
        with tempfile.TemporaryDirectory() as d:
            src, dst = self.make_raw(os.path.join(d, "raw")), os.path.join(d, "copia", "raw.tar")
            mark = os.path.join(d, "copia", "COPIA_FINAL.txt")
            unreadable = os.path.join(src, "camp", "runs.csv")
            os.chmod(unreadable, 0)
            try:
                p = self.sh(COPY, "final", src, dst, mark, "rótulo")
            finally:
                os.chmod(unreadable, 0o644)
            self.assertEqual(p.returncode, 1, p.stdout)
            with open(mark) as f:
                text = f.read()
            self.assertNotIn("cópia final completa", text)
            self.assertIn("INCOMPLETA", text)


class PreflightUnits(unittest.TestCase):
    def test_time_left(self):
        cases = {"1-02:03:04": 93784, "2:03:04": 7384, "03:04": 184, "45": 45, "UNLIMITED": None, "INVALID": None,
                 "": None, "x-1:00": None}
        for text, want in cases.items():
            self.assertEqual(P.parse_time_left(text), want, text)

    def test_lock_against_supported_clocks(self):
        rtx4090 = "\n".join(f"10501, {g}" for g in range(210, 3151, 15)) + "\n405, 210\n"
        l40s = "\n".join(f"9001, {g}" for g in range(390, 2521, 15)) + "\n405, 405\n405, 390\n"
        self.assertEqual(P.lock_supported(P.parse_supported_pairs(rtx4090), 2535), (True, 3150))
        self.assertEqual(P.lock_supported(P.parse_supported_pairs(l40s), 2535), (False, 2520))

    def test_default_platform_by_partition(self):
        self.assertEqual(P.default_platform("grace"), "experiments/platforms/pcad-grace-factorial.json")
        for partition in ("tupi", "poti", "", None):
            self.assertEqual(P.default_platform(partition), "experiments/platforms/pcad-tupi-factorial.json")

    @staticmethod
    def args(**kw):
        base = {k: None for k in ("scratch", "container", "archive", "lock", "lock_mode", "background", "work", "backup",
                                  "min_free_gib")}
        return argparse.Namespace(**{**base, "set": "full", **kw})

    def test_resolution_matches_factorial_sbatch(self):
        tupi, home, commit = shared_lock(TUPI), "/casa/teste", "16b2b4c" + "0" * 33
        v = P.resolve_values(self.args(), tupi, "tupi5", "x86_64", RTX4090, env={}, home=home, commit=commit)
        scratch = os.path.expandvars("/scratch/$USER")
        self.assertEqual((v["lock"], v["lock_mode"]), ("2535", "fixed"))
        self.assertEqual(v["background"], "16-31")
        self.assertEqual(v["scratch"], scratch)
        self.assertEqual(v["work"], scratch + "/stencil-factorial-full-16b2b4c")
        self.assertEqual(v["backup"], "/casa/teste/stencil-factorial-full/16b2b4c/tupi5")
        self.assertEqual(v["min_free"], 150)
        v = P.resolve_values(self.args(), tupi, "tupi5", "x86_64", RTX4090, env={"STENCIL_CLOCK_MHZ": "0"}, home=home)
        self.assertEqual((v["lock"], v["lock_mode"]), ("", "probe"))
        v = P.resolve_values(self.args(), tupi, "tupi1", "x86_64", RTX4090, env={}, home=home)
        self.assertEqual((v["lock"], v["lock_mode"], v["background"]), ("2535", "verify", "auto"))
        v = P.resolve_values(self.args(lock="2400", backup="/b"), tupi, "tupi1", "x86_64", RTX4090, env={}, home=home)
        self.assertEqual((v["lock"], v["lock_mode"], v["backup"]), ("2400", "fixed", "/b"))

    def test_cpu_checks_document_what_the_node_lacks(self):
        def levels(tree_kw, plat=None):
            saved = P.CPU
            with tempfile.TemporaryDirectory() as root:
                fake_cpu_tree(root, **tree_kw)
                P.CPU = root
                try:
                    r = P.Report()
                    P.check_cpu_controls(r, plat or {"controls": {}})
                    return {ln.split(":", 1)[0].split(maxsplit=1)[1]: ln.split()[0] for ln in r.lines}
                finally:
                    P.CPU = saved
        cppc = levels({})  # ARM com nominal e sem arquivo de boost: equivalentes
        self.assertEqual((cppc["boost"], cppc["frequência base"]), ("OK", "OK"))
        bare = levels({"nominal_mhz": None})  # nem arquivo de boost nem nominal: documentado
        self.assertEqual((bare["boost"], bare["frequência base"]), ("AVISO", "AVISO"))
        blocked = levels({"nominal_mhz": None}, {"controls": {"unsupported": "block"}})
        self.assertEqual(blocked["boost"], "BLOQUEIO")
        no_perf = levels({"governors": "schedutil powersave"})
        self.assertEqual(no_perf["CPU"], "AVISO")

    def test_backup_folder_with_another_nodes_archive_blocks(self):
        with tempfile.TemporaryDirectory() as backup:
            write(os.path.join(backup, "COPIA_FINAL.txt"),
                  "2026-11-09T23:47:52Z job 835860, nó tupi1, commit abc: cópia final completa (raw.tar: 2 arquivos)")
            for node, level in (("tupi5", "BLOQUEIO"), ("tupi1", "OK")):  # o mesmo nó retomando não bloqueia
                r = P.Report()
                P.check_backup(r, backup, node, "full")
                self.assertTrue(r.lines[0].startswith(level), r.lines[0])

    def test_full_set_time_note_does_not_reuse_the_old_estimate(self):
        def line(left_h, set_name="full"):
            r = P.Report()
            P.check_time(r, {"left_s": left_h * 3600}, set_name)
            return r.lines[0]
        short, long_ = line(10), line(40)
        self.assertTrue(short.startswith("AVISO"), short)  # nem as execuções de desempenho caberiam
        self.assertTrue(long_.startswith("INFO"), long_)
        self.assertIn("ainda não foi medida", short)
        self.assertTrue(line(1, "smoke").startswith("OK"))


class UnifiedRunnerChoice(unittest.TestCase):
    """O executor vem do desenho (DEC-039): o unificado (DEC-038) só roda em run_experiment.py, que aplica a semente de
    cada réplica e as fases de evidência; run_campaign.py o recusa."""
    FULL = os.path.join(ROOT, "experiments", "design", "precision_factorial.csv")
    SMOKE = os.path.join(ROOT, "experiments", "design", "precision_factorial_smoke.csv")

    def test_unified_designs_use_the_evidence_runner(self):
        for design in (self.FULL, self.SMOKE):
            self.assertEqual(C.design_runner(design), "experiments/runner/run_experiment.py")
        p = subprocess.run([sys.executable, os.path.join(RUNNER, "common.py"), "design-runner", self.SMOKE],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.stdout.strip(), "experiments/runner/run_experiment.py", p.stderr)

    def test_other_designs_keep_the_campaign_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            design = os.path.join(tmp, "antigo.csv")
            with open(design, "w") as f:
                f.write("run_order\n1\n")
            self.assertEqual(C.design_runner(design), "experiments/runner/run_campaign.py")  # sem metadados
            with open(os.path.join(tmp, "antigo.meta.json"), "w") as f:
                json.dump({"schema": "outro"}, f)
            self.assertEqual(C.design_runner(design), "experiments/runner/run_campaign.py")

    def test_campaign_runner_refuses_a_unified_design(self):
        with tempfile.TemporaryDirectory() as build:
            p = subprocess.run([sys.executable, os.path.join(RUNNER, "run_campaign.py"), "--design", self.SMOKE,
                                "--platform", TUPI, "--build-dir", build, "--dry-run"],
                               capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("execute-o com experiments/runner/run_experiment.py", p.stderr)


class PreflightEndToEnd(unittest.TestCase):
    def test_runs_to_the_end_outside_a_job_and_blocks(self):
        with tempfile.TemporaryDirectory() as home:
            p = subprocess.run([sys.executable, os.path.join(RUNNER, "preflight.py"), "--no-network", "--node", "tupi5"],
                               capture_output=True, text=True, env=clean_env(home), cwd=ROOT, timeout=300)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertIn("BLOQUEIO job: SLURM_JOB_ID não definida", p.stdout)
            self.assertIn("trava de clock:", p.stdout)  # 2535 MHz conferida contra esta GPU (ou não conferida)
            self.assertIn("resultado: ", p.stdout)
            self.assertEqual(created(home), [], "a verificação prévia não pode criar pastas do experimento")


class FactorialDryRun(unittest.TestCase):
    """factorial.sbatch até a verificação prévia (STENCIL_DRY_RUN=1), com o nome do nó e o modelo da GPU trocados
    por funções exportadas (hostname -s, nvidia-smi); o PATH do script põe os diretórios do sistema na frente, então
    executáveis falsos não serviriam. A verificação prévia, em Python, usa o nvidia-smi real."""

    def run_as(self, node, partition, gpu=None, **extra):
        with tempfile.TemporaryDirectory() as home:
            fake = {"BASH_FUNC_hostname%%": f"() {{ echo {node}; }}"}
            if gpu:
                fake["BASH_FUNC_nvidia-smi%%"] = f'() {{ echo "{gpu}"; }}'
            env = clean_env(home, SLURM_JOB_ID="4242", SLURM_JOB_PARTITION=partition, STENCIL_DRY_RUN="1", **fake, **extra)
            p = subprocess.run(["bash", FACTORIAL], capture_output=True, text=True, env=env, cwd=ROOT, timeout=300)
            self.assertEqual(created(home), [], "o modo de teste não pode criar pastas do experimento")
            return p.stdout + p.stderr, home, p.returncode

    def test_tupi5_calibrates_its_lock_keeps_its_cpus_and_uses_the_latest_commit(self):
        out, home, code = self.run_as("tupi5", "tupi", RTX4090)
        c7 = git("rev-parse", "HEAD", cwd=ROOT)[:7]
        self.assertIn("plataforma experiments/platforms/pcad-tupi-factorial.json; executor run_experiment.py", out)
        self.assertIn(f"commit {c7}; trabalho ", out)
        self.assertIn(f"/stencil-factorial-full-{c7}; cópias em {home}/stencil-factorial-full/{c7}/tupi5", out)
        self.assertIn("trava calibrada nesta sessão (varredura sem trava, verificação sob carga e degraus abaixo; DIFF-43); "
                      "CPUs de fundo 16-31", out)
        self.assertIn("verificação prévia em tupi5", out)
        self.assertEqual(code, 1, out)  # fora de um job de verdade: bloqueio, nada alterado

    def test_validation_set_runs_its_own_design_and_folders(self):
        # DEC-045: a validação das estratégias tem desenho, pasta de trabalho e cópias próprios; um conjunto desconhecido
        # para o job antes de qualquer alteração.
        out, home, code = self.run_as("tupi5", "tupi", RTX4090, STENCIL_SET="validation")
        c7 = git("rev-parse", "HEAD", cwd=ROOT)[:7]
        self.assertIn("conjunto validation", out)
        self.assertIn(f"/stencil-factorial-validation-{c7}; cópias em {home}/stencil-factorial-validation/{c7}/tupi5", out)
        self.assertIn("verificação prévia em tupi5", out)
        self.assertEqual(code, 1, out)
        out, _, code = self.run_as("tupi5", "tupi", RTX4090, STENCIL_SET="outro")
        self.assertIn("STENCIL_SET deve ser full, smoke, validation ou acceptance: outro", out)
        self.assertEqual(code, 1)

    def test_acceptance_set_runs_its_own_design_and_folders(self):
        # DEC-046: a conferência das regras na GPU tem desenho, pasta de trabalho e cópias próprios.
        out, home, code = self.run_as("tupi5", "tupi", RTX4090, STENCIL_SET="acceptance")
        c7 = git("rev-parse", "HEAD", cwd=ROOT)[:7]
        self.assertIn("conjunto acceptance", out)
        self.assertIn(f"/stencil-factorial-acceptance-{c7}; cópias em {home}/stencil-factorial-acceptance/{c7}/tupi5", out)
        self.assertIn("verificação prévia em tupi5", out)
        self.assertEqual(code, 1, out)

    def test_previous_commit_can_be_resumed(self):
        old = git("rev-parse", "HEAD~1", cwd=ROOT)
        out, home, _ = self.run_as("tupi5", "tupi", RTX4090, STENCIL_COMMIT=old)
        self.assertIn(f"commit {old[:7]} (STENCIL_COMMIT)", out)
        self.assertIn(f"cópias em {home}/stencil-factorial-full/{old[:7]}/tupi5", out)
        out, _, code = self.run_as("tupi5", "tupi", RTX4090, STENCIL_COMMIT="naoexiste")
        self.assertIn("commit naoexiste inexistente", out)
        self.assertEqual(code, 1)

    def test_replicates_from_the_environment_are_refused_outside_a_chain(self):
        # DEC-044: a divisão dos blocos entre nós só existe com shards.py plan --replicates; uma STENCIL_REPLICATES esquecida
        # no ambiente de uma execução direta para o job antes de qualquer alteração (run_as confere que nada foi criado).
        out, _, code = self.run_as("tupi5", "tupi", RTX4090, STENCIL_REPLICATES="1..5")
        self.assertEqual(code, 1, out)
        self.assertIn("STENCIL_REPLICATES=1..5 fora de uma cadeia", out)
        self.assertNotIn("verificação prévia em", out)

    def test_tupi1_calibrates_its_lock_too(self):
        out, _, _ = self.run_as("tupi1", "tupi", RTX4090)
        self.assertIn("trava calibrada nesta sessão (varredura sem trava, verificação sob carga e degraus abaixo; DIFF-43); "
                      "CPUs de fundo auto", out)

    def test_other_gpu_model_is_probed(self):
        out, _, _ = self.run_as("tupi1", "tupi", "NVIDIA GeForce RTX 3070")
        self.assertIn("trava calibrada nesta sessão (varredura sem trava, verificação sob carga e degraus abaixo; DIFF-43); "
                      "CPUs de fundo auto", out)

    def test_user_overrides(self):
        out, _, _ = self.run_as("tupi5", "tupi", RTX4090, STENCIL_CLOCK_MHZ="0")
        self.assertIn("trava calibrada nesta sessão (varredura sem trava, verificação sob carga e degraus abaixo; DIFF-43); "
                      "CPUs de fundo 16-31", out)
        out, _, _ = self.run_as("tupi1", "tupi", RTX4090, STENCIL_CLOCK_MHZ="2400")
        self.assertIn("trava 2400 MHz, aplicada direto (dada em STENCIL_CLOCK_MHZ)", out)
        out, _, code = self.run_as("tupi1", "tupi", RTX4090, STENCIL_CLOCK_MHZ="rápido")
        self.assertIn("trava da GPU indefinida", out)
        self.assertEqual(code, 1)

    def test_grace_partition_selects_its_platform_and_verifies_its_lock(self):
        out, _, _ = self.run_as("grace1", "grace", L40S)
        self.assertIn("plataforma experiments/platforms/pcad-grace-factorial.json", out)
        self.assertIn("NVIDIA L40S", out)
        self.assertIn("trava calibrada nesta sessão (varredura sem trava, verificação sob carga e degraus abaixo; DIFF-43); "
                      "CPUs de fundo auto", out)


if __name__ == "__main__":
    unittest.main()
