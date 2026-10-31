"""Utilitários dos testes: só biblioteca padrão (rodam também em nós de cluster sem numpy).

Cada teste recebe --build-dir, grava saídas em <build>/test-output/<teste>/ (recriado a cada execução,
para inspeção) e termina com código != 0 se alguma verificação falhar.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from array import array

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RODINIA_DATA = os.path.join(ROOT, "third_party", "rodinia_3.1", "data", "hotspot3D")
U = {"f32": 2.0 ** -24, "f64": 2.0 ** -53}  # unidade de arredondamento (round-to-nearest)
DTYPE = {"fp32": "f32", "fp64": "f64"}


class Test:
    def __init__(self, name):
        ap = argparse.ArgumentParser()
        ap.add_argument("--build-dir", required=True)
        self.build = os.path.abspath(ap.parse_args().build_dir)
        self.out = os.path.join(self.build, "test-output", name)
        shutil.rmtree(self.out, ignore_errors=True)
        os.makedirs(self.out)
        self.failures = 0
        self.checks = 0

    def exe(self, name):
        return os.path.join(self.build, name)

    def run(self, cmd, expect=0, cwd=None):
        env = dict(os.environ, LC_ALL="C")
        p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env, cwd=cwd)
        if expect is not None and p.returncode != expect:
            raise AssertionError(f"{' '.join(map(str, cmd))} -> código {p.returncode} (esperado {expect})\n"
                                 f"stdout: {p.stdout[-2000:]}\nstderr: {p.stderr[-2000:]}")
        return p

    def hotspot(self, outdir, *args, exe="hotspot3d", expect=0):
        """Executa o HotSpot3D adaptado (NVML desligado nos testes) e devolve result.json."""
        outdir = os.path.join(self.out, outdir)
        self.run([self.exe(exe), "--output-dir", outdir, "--nvml-interval-ms", "0", *args], expect)
        with open(os.path.join(outdir, "result.json")) as f:
            r = json.load(f)
        r["_dir"] = outdir
        return r

    def compare(self, ref, ref_dtype, cand, cand_dtype):
        p = self.run([self.exe("stencil_compare"), "--reference", ref, "--reference-dtype", ref_dtype,
                      "--candidate", cand, "--candidate-dtype", cand_dtype])
        return json.loads(p.stdout)

    def check(self, cond, msg):
        self.checks += 1
        if not cond:
            self.failures += 1
        print(("ok   " if cond else "FAIL ") + msg, flush=True)
        return cond

    def finish(self):
        print(f"{self.checks - self.failures}/{self.checks} verificações aprovadas")
        sys.exit(1 if self.failures else 0)


def read_array(path, dtype):
    a = array("f" if dtype == "f32" else "d")
    with open(path, "rb") as f:
        a.frombytes(f.read())
    return a


def same_bytes(p1, p2):
    with open(p1, "rb") as a, open(p2, "rb") as b:
        return a.read() == b.read()
